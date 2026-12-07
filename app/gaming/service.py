from __future__ import annotations

import json
import os
import re
import subprocess
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from app.optimizer import ApplyReport, OptimizerService
from app.settings import data_root


class GamingError(Exception):
    pass


def _atomic_write_json(path: Path, payload: object, *, indent: int | None = None) -> None:
    """Write a JSON store atomically so a crash cannot truncate saved data."""
    text = json.dumps(payload, ensure_ascii=False, indent=indent)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        with tmp.open("w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        tmp.replace(path)
    except OSError:
        tmp.unlink(missing_ok=True)
        raise


def _quarantine_store(path: Path) -> str | None:
    stamp = time.strftime("%Y%m%d_%H%M%S")
    target = path.with_name(f"{path.name}.corrupt-{stamp}")
    try:
        path.replace(target)
        return str(target)
    except OSError:
        return None


def _report_with_error(report: ApplyReport, error: str) -> ApplyReport:
    return ApplyReport(
        applied=report.applied,
        errors=report.errors + (error,),
        restore_point=report.restore_point,
        restore_status=report.restore_status,
    )


GAMING_PROFILES = ("BALANCED", "GAMING", "PERFORMANCE")


@dataclass(frozen=True, slots=True)
class GameSpec:
    id: str
    name: str
    steam_folder: str
    exe_names: tuple[str, ...]
    appid: str = ""
    profile: str = "GAMING"


KNOWN_GAMES: tuple[GameSpec, ...] = (
    GameSpec("pubg", "PUBG: BATTLEGROUNDS", "PUBG", ("TslGame.exe",), "578080"),
    GameSpec(
        "cs2", "Counter-Strike 2", "Counter-Strike Global Offensive", ("cs2.exe",), "730"
    ),
    GameSpec("dota2", "Dota 2", "dota 2", ("dota2.exe",), "570"),
    GameSpec(
        "arc_raiders",
        "ARC Raiders",
        "Arc Raiders",
        ("PioneerGame.exe",),
        "1808500",
    ),
)


@dataclass(frozen=True, slots=True)
class DetectedGame:
    id: str
    name: str
    source: str
    location: str
    installed: bool
    running: bool
    custom: bool = False
    cover: str = ""
    appid: str = ""
    profile: str = "GAMING"


def default_steam_roots() -> list[str]:
    roots: list[str] = []
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            steam_path, _vtype = winreg.QueryValueEx(key, "SteamPath")
        roots.append(str(steam_path))
    except OSError:
        pass
    for candidate in (r"C:\Program Files (x86)\Steam", r"C:\Program Files\Steam"):
        if os.path.isdir(candidate):
            roots.append(candidate)

    libraries: list[str] = []
    for root in roots:
        vdf = Path(root) / "steamapps" / "libraryfolders.vdf"
        if not vdf.exists():
            continue
        try:
            text = vdf.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for match in re.finditer(r'"path"\s*"([^"]+)"', text):
            # VDF only escapes backslashes and quotes. Decoding via
            # unicode_escape would mangle non-ASCII library paths (e.g. "Ігри").
            path = match.group(1).replace("\\\\", "\\").replace('\\"', '"')
            libraries.append(path)
    roots.extend(libraries)

    seen: set[str] = set()
    unique: list[str] = []
    for root in roots:
        normalized = str(Path(root)).lower()
        if normalized not in seen:
            seen.add(normalized)
            unique.append(root)
    return unique


def _find_cover(root: Path, appid: str) -> str:
    """Best-effort Steam cover art lookup (portrait capsule first, then header)."""
    if not appid:
        return ""
    cache = root / "appcache" / "librarycache"
    candidates = (
        cache / appid / "library_600x900.jpg",
        cache / appid / "header.jpg",
        cache / f"{appid}_header.jpg",
        cache / f"{appid}_library_600x900.jpg",
    )
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return ""


def _find_exe(folder: Path, exe_names: Sequence[str], depth: int = 5) -> str | None:
    wanted = {name.lower() for name in exe_names}
    level = [folder]
    for _ in range(depth):
        next_level: list[Path] = []
        for directory in level:
            try:
                for child in directory.iterdir():
                    if child.is_file() and child.name.lower() in wanted:
                        return str(child)
                    if child.is_dir():
                        next_level.append(child)
            except OSError:
                continue
        level = next_level
    return None


def _acf_value(text: str, key: str) -> str:
    """Read a top-level KeyValues string from a Steam manifest."""
    match = re.search(rf'"{re.escape(key)}"\s+"((?:[^"\\]|\\.)*)"', text)
    if not match:
        return ""
    return match.group(1).replace("\\\\", "\\").replace('\\"', '"')


def _parse_manifest(path: Path) -> tuple[str, str, str] | None:
    """Return ``(appid, name, installdir)`` for one ``appmanifest_*.acf``."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    appid = _acf_value(text, "appid")
    name = _acf_value(text, "name")
    installdir = _acf_value(text, "installdir")
    if not appid.isdigit() or not name or not installdir:
        return None
    return appid, name, installdir


@dataclass(frozen=True, slots=True)
class SteamApp:
    appid: str
    name: str
    folder: Path
    root: Path


def _scan_steam_manifests(roots: Sequence[Path]) -> list[SteamApp]:
    """Enumerate every installed Steam app that has a real install folder."""
    found: list[SteamApp] = []
    seen: set[str] = set()
    for root in roots:
        steamapps = root / "steamapps"
        if not steamapps.is_dir():
            continue
        try:
            manifests = sorted(steamapps.glob("appmanifest_*.acf"))
        except OSError:
            continue
        for manifest in manifests:
            parsed = _parse_manifest(manifest)
            if parsed is None:
                continue
            appid, name, installdir = parsed
            if appid in seen:
                continue
            folder = steamapps / "common" / installdir
            if not folder.is_dir():
                continue
            seen.add(appid)
            found.append(SteamApp(appid=appid, name=name, folder=folder, root=root))
    return found


_NON_GAME_NAME_PARTS = (
    "steamworks",
    "redistributable",
    "steam linux runtime",
    "proton",
    "steamvr",
    "steam client",
)
_SKIP_EXE_PREFIXES = (
    "unins",
    "vcredist",
    "vc_redist",
    "dxsetup",
    "dxwebsetup",
    "dotnet",
    "eula",
    "crashreport",
    "unitycrashhandler",
    "installermessage",
    "notification_helper",
    "steamerrorreporter",
)
_SKIP_EXE_NAMES = {"launcher.exe", "config.exe", "setup.exe", "install.exe"}


def _looks_like_tool(name: str) -> bool:
    lowered = name.lower()
    return any(part in lowered for part in _NON_GAME_NAME_PARTS)


def _is_helper_exe(name: str) -> bool:
    lowered = name.lower()
    return lowered in _SKIP_EXE_NAMES or lowered.startswith(_SKIP_EXE_PREFIXES)


def _find_game_exes(folder: Path, depth: int = 3, limit: int = 8) -> list[Path]:
    """Bounded BFS for plausible game executables inside an install folder."""
    found: list[Path] = []
    level = [folder]
    for _ in range(depth):
        next_level: list[Path] = []
        for directory in level:
            try:
                children = list(directory.iterdir())
            except OSError:
                continue
            for child in children:
                if child.is_file() and child.suffix.lower() == ".exe":
                    if not _is_helper_exe(child.name):
                        found.append(child)
                        if len(found) >= limit:
                            return found
                elif child.is_dir():
                    next_level.append(child)
        level = next_level
    return found


def _pick_main_exe(exes: Sequence[Path]) -> Path | None:
    if not exes:
        return None

    def _size(path: Path) -> int:
        try:
            return path.stat().st_size
        except OSError:
            return 0

    return max(exes, key=_size)


def _default_open_uri(uri: str) -> None:
    import os

    startfile = getattr(os, "startfile", None)
    if startfile is None:
        raise OSError("opening URIs is not supported on this platform")
    startfile(uri)


class GamingService:
    def __init__(
        self,
        *,
        steam_roots: Callable[[], list[str]] | None = None,
        custom_store: str | Path | None = None,
        profile_store: str | Path | None = None,
        mode_store: str | Path | None = None,
        optimizer: OptimizerService | None = None,
        running_names: Callable[[], Sequence[str]] | None = None,
        popen: Callable[..., object] | None = None,
        open_uri: Callable[[str], object] | None = None,
        running_cache_s: float = 5.0,
    ) -> None:
        self.custom_store = Path(custom_store) if custom_store else (
            data_root() / "gaming_custom.json"
        )
        self.profile_store = Path(profile_store) if profile_store else (
            data_root() / "gaming_profiles.json"
        )
        self.mode_store = Path(mode_store) if mode_store else (
            data_root() / "gaming_mode.json"
        )
        self._steam_roots = steam_roots or default_steam_roots
        self._optimizer = optimizer or OptimizerService()
        self._running_names = running_names or self._psutil_running_names
        self._popen = popen or subprocess.Popen
        self._open_uri = open_uri or _default_open_uri
        self._running_cache_s = running_cache_s
        self._running_cached_until = 0.0
        self._running_cached_value = False
        self._steam_targets_until = 0.0
        self._steam_targets: set[str] = set()
        # The applied-profile backup survives restarts; if it was a GAMING profile
        # the mode really is still on, so restore the flag instead of lying "off".
        self._active, self._active_profile, self._auto = self._load_mode_state()
        self.state_uncertain = False
        self.last_report: ApplyReport | None = None

    @property
    def active(self) -> bool:
        return self._active

    @property
    def active_profile(self) -> str:
        return self._active_profile

    @property
    def auto_active(self) -> bool:
        """True when the current mode was applied by the automatic game watcher."""
        return self._auto

    def is_game_running(self) -> bool:
        now = time.monotonic()
        if self._running_cache_s > 0 and now < self._running_cached_until:
            return self._running_cached_value
        try:
            running = {str(name).lower() for name in self._running_names()}
        except OSError:
            running = set()
        targets = {exe.lower() for spec in KNOWN_GAMES for exe in spec.exe_names}
        targets |= self._steam_exe_targets()
        try:
            for entry in self._load_custom():
                exe = Path(str(entry.get("exe", "")))
                if exe.name:
                    targets.add(exe.name.lower())
        except GamingError:
            pass
        value = bool(targets & running)
        self._running_cached_value = value
        self._running_cached_until = now + self._running_cache_s
        return value

    def _steam_exe_targets(self) -> set[str]:
        """Executable names of every scanned Steam game, cached for a while.

        Folder walks are heavier than a plain process-name lookup, so the result
        is cached for at least a minute even when the running-name cache is short.
        """
        now = time.monotonic()
        if now < self._steam_targets_until:
            return self._steam_targets
        targets: set[str] = set()
        try:
            roots = [Path(r) for r in self._steam_roots()]
            for entry in _scan_steam_manifests(roots):
                if _looks_like_tool(entry.name):
                    continue
                for exe in _find_game_exes(entry.folder, depth=2, limit=4):
                    targets.add(exe.name.lower())
        except OSError:
            targets = set()
        self._steam_targets = targets
        self._steam_targets_until = now + max(self._running_cache_s, 60.0)
        return targets

    # ---------- detection ----------

    def detect(self) -> list[DetectedGame]:
        running = {name.lower() for name in self._running_names()}
        roots = [Path(r) for r in self._steam_roots()]
        manifests = _scan_steam_manifests(roots)
        by_appid = {entry.appid: entry for entry in manifests}
        games: list[DetectedGame] = []
        claimed_ids: set[str] = set()
        claimed_appids: set[str] = set()

        for spec in KNOWN_GAMES:
            exe_path: str | None = None
            location = ""
            cover = ""
            appid = spec.appid
            known_entry = by_appid.get(spec.appid) if spec.appid else None
            if known_entry is not None:
                folder = known_entry.folder
                location = str(folder)
                exe_path = _find_exe(folder, spec.exe_names)
                cover = _find_cover(known_entry.root, spec.appid)
            else:
                for root in roots:
                    folder = root / "steamapps" / "common" / spec.steam_folder
                    if folder.is_dir():
                        location = str(folder)
                        exe_path = _find_exe(folder, spec.exe_names)
                        cover = _find_cover(root, spec.appid)
                        break
            games.append(
                DetectedGame(
                    id=spec.id,
                    name=spec.name,
                    source="Steam",
                    location=exe_path or location,
                    installed=bool(location),
                    running=any(name.lower() in running for name in spec.exe_names),
                    cover=cover,
                    appid=appid,
                    profile=self.profile_for(spec.id),
                )
            )
            claimed_ids.add(spec.id)
            if appid:
                claimed_appids.add(appid)

        # Discover every other installed Steam game from its app manifest so the
        # launcher is not limited to the hand-curated KNOWN_GAMES list.
        for app in manifests:
            appid = app.appid
            if appid in claimed_appids:
                continue
            if _looks_like_tool(app.name):
                continue
            game_id = f"steam:{appid}"
            if game_id in claimed_ids:
                continue
            exes = _find_game_exes(app.folder)
            main_exe = _pick_main_exe(exes)
            games.append(
                DetectedGame(
                    id=game_id,
                    name=app.name,
                    source="Steam",
                    location=str(main_exe or app.folder),
                    installed=True,
                    running=any(exe.name.lower() in running for exe in exes),
                    cover=_find_cover(app.root, appid),
                    appid=appid,
                    profile=self.profile_for(game_id),
                )
            )
            claimed_ids.add(game_id)

        for entry in self._load_custom():
            exe = Path(entry["exe"])
            games.append(
                DetectedGame(
                    id=entry["id"],
                    name=entry["name"],
                    source="Custom",
                    location=entry["exe"],
                    installed=exe.exists(),
                    running=exe.name.lower() in running,
                    custom=True,
                    profile=self.profile_for(entry["id"]),
                )
            )

        games.sort(key=lambda g: (not g.installed, g.name.lower()))
        return games

    def game_by_id(self, games: list[DetectedGame], game_id: str) -> DetectedGame | None:
        for game in games:
            if game.id == game_id:
                return game
        return None

    # ---------- per-game profiles ----------

    def profiles(self) -> dict[str, str]:
        if not self.profile_store.exists():
            return {}
        try:
            data = json.loads(self.profile_store.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            _quarantine_store(self.profile_store)
            return {}
        if not isinstance(data, dict):
            _quarantine_store(self.profile_store)
            return {}
        return {
            str(key): str(value)
            for key, value in data.items()
            if str(value) in GAMING_PROFILES
        }

    def profile_for(self, game_id: str) -> str:
        known = {spec.id: spec.profile for spec in KNOWN_GAMES}
        return self.profiles().get(game_id, known.get(game_id, "GAMING"))

    def set_game_profile(self, game_id: str, profile: str) -> str:
        if profile not in GAMING_PROFILES:
            raise GamingError(f"unknown gaming profile: {profile}")
        entries = self.profiles()
        entries[game_id] = profile
        try:
            _atomic_write_json(self.profile_store, entries, indent=2)
        except OSError as e:
            raise GamingError(f"cannot save game profiles: {e}") from e
        return profile

    def _load_mode_state(self) -> tuple[bool, str, bool]:
        backup_profile = self._optimizer.backup_profile()
        fallback = backup_profile == "GAMING"
        if self.mode_store.exists():
            try:
                data = json.loads(self.mode_store.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                _quarantine_store(self.mode_store)
                data = None
            if isinstance(data, dict):
                profile = str(data.get("profile", "GAMING"))
                if profile in GAMING_PROFILES:
                    return bool(data.get("active")), profile, bool(data.get("auto"))
                _quarantine_store(self.mode_store)
        return fallback, "GAMING", False

    def _save_mode_state(self, active: bool, profile: str) -> None:
        try:
            _atomic_write_json(
                self.mode_store,
                {"active": active, "profile": profile, "auto": self._auto},
            )
        except OSError as e:
            raise GamingError(f"cannot save gaming mode state: {e}") from e

    # ---------- custom games ----------

    def add_custom(self, name: str, exe: str) -> DetectedGame:
        name = name.strip()
        if not name:
            raise GamingError("game name is required")
        path = Path(exe)
        if not path.is_file():
            raise GamingError(f"executable not found: {exe}")
        game_id = f"custom:{re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')}"
        entries = self._load_custom()
        if any(e["id"] == game_id for e in entries):
            raise GamingError(f"{name} is already added")
        entries.append({"id": game_id, "name": name, "exe": str(path)})
        self._save_custom(entries)
        return DetectedGame(
            id=game_id,
            name=name,
            source="Custom",
            location=str(path),
            installed=True,
            running=False,
            custom=True,
        )

    def remove_custom(self, game_id: str) -> str:
        if not game_id.startswith("custom:"):
            raise GamingError("only custom entries can be removed")
        entries = self._load_custom()
        remaining = [e for e in entries if e["id"] != game_id]
        if len(remaining) == len(entries):
            raise GamingError("custom game not found")
        self._save_custom(remaining)
        return game_id

    # ---------- launch ----------

    def launch(self, game: DetectedGame) -> int:
        if not game.installed or not game.location:
            raise GamingError(f"{game.name} is not installed")
        if game.appid:
            try:
                self._open_uri(f"steam://rungameid/{game.appid}")
                return 0
            except OSError:
                pass
        path = Path(game.location)
        if not path.is_file():
            raise GamingError(f"{game.name} executable missing: {game.location}")
        try:
            process = self._popen([str(path)], cwd=str(path.parent))
        except OSError as e:
            raise GamingError(f"cannot start {game.name}: {e}") from e
        return int(getattr(process, "pid", 0) or 0)

    # ---------- gaming mode ----------

    def activate(
        self,
        *,
        with_restore_point: bool = True,
        profile: str = "GAMING",
        auto: bool = False,
        avoid_elevation: bool = False,
    ) -> ApplyReport:
        if profile not in GAMING_PROFILES:
            raise GamingError(f"unknown gaming profile: {profile}")
        report = self._optimizer.apply_profile(
            profile,
            with_restore_point=with_restore_point,
            avoid_elevation=avoid_elevation,
        )
        self._active = bool(report.applied)
        self._auto = bool(auto and self._active)
        partial = bool(report.applied and report.errors)
        if self._active:
            self._active_profile = profile
        try:
            self._save_mode_state(self._active, self._active_profile)
            self.state_uncertain = partial
        except GamingError as e:
            self.state_uncertain = True
            report = _report_with_error(
                report, f"mode state: {e}; status may be wrong after restart"
            )
        self.last_report = report
        return report

    def deactivate(self) -> ApplyReport:
        report = self._optimizer.revert()
        # A failed revert leaves the GAMING backup in place, so the mode is
        # still on. Only a clean revert (backup removed) turns it off.
        self._active = bool(report.errors)
        self._auto = False
        partial = bool(report.errors)
        try:
            self._save_mode_state(self._active, self._active_profile)
            self.state_uncertain = partial
        except GamingError as e:
            self.state_uncertain = True
            report = _report_with_error(
                report, f"mode state: {e}; status may be wrong after restart"
            )
        self.last_report = report
        return report

    # ---------- internals ----------

    @staticmethod
    def _psutil_running_names() -> Sequence[str]:
        import psutil

        names: list[str] = []
        for proc in psutil.process_iter(["name"]):
            try:
                name = proc.info.get("name")
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
            if name:
                names.append(str(name))
        return names

    def _load_custom(self) -> list[dict]:
        if not self.custom_store.exists():
            return []
        try:
            data = json.loads(self.custom_store.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            _quarantine_store(self.custom_store)
            return []
        if not isinstance(data, list):
            _quarantine_store(self.custom_store)
            return []
        return [e for e in data if isinstance(e, dict) and {"id", "name", "exe"} <= set(e)]

    def _save_custom(self, entries: list[dict]) -> None:
        try:
            _atomic_write_json(self.custom_store, entries, indent=2)
        except OSError as e:
            raise GamingError(f"cannot save custom games: {e}") from e
