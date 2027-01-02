from __future__ import annotations

import json
import logging
import os
import shutil
import sys
import time
from pathlib import Path
from typing import Any

# NOTE: stdlib logging on purpose — importing app.logs here would create a
# circular import (app.logs.service already imports app.settings).
log = logging.getLogger("pcoptimizer.settings")

APP_NAME = "PCOptimizer_PRO"

DEFAULTS: dict[str, Any] = {
    "monitor_profile": "BALANCED",
    "sample_interval_ms": 1000,
    "minimize_to_tray": True,
    "start_minimized": False,
    "tray_metrics": True,
    "update_check_enabled": True,
    "log_level": "INFO",
    "theme": "TITANIUM",
    "ui_scale": 100,
    "language": "UA",
    "temp_alerts_enabled": True,
    "alerts_quiet_during_games": True,
    "auto_gaming_mode": False,
    "usage_alerts_enabled": True,
    "first_run_completed": True,
    "clean_auto_enabled": False,
    "dashboard_hidden": "",
    "overlay_enabled": False,
    "overlay_position": "",
    "presentmon_csv_path": "",
}

CHOICES: dict[str, tuple[str, ...]] = {
    "log_level": ("DEBUG", "INFO", "WARNING", "ERROR"),
    "monitor_profile": ("ECO", "BALANCED", "PERFORMANCE"),
    "theme": ("GRAPHITE", "TRUE_BLACK", "TITANIUM", "FOREST", "BURGUNDY", "MIDNIGHT",
              "AUBERGINE", "ESPRESSO", "ARCTIC", "IVORY", "MONO", "SAGE", "CYBER",
              "INDUSTRIAL", "TACTICAL", "PURPLE", "GREEN", "AMOLED"),
    "language": ("UA", "EN"),
}

RANGES: dict[str, tuple[int, int]] = {
    "sample_interval_ms": (250, 10000),
    "ui_scale": (100, 150),
}


class SettingsError(ValueError):
    pass


def data_root() -> Path:
    """Directory that holds settings, logs and other runtime data.

    Resolution order:
      1. PCOPTIMIZER_DATA env var (explicit override), e.g. D:\\...\\PCOptimizer_PRO\\data
      2. <executable dir>/data — for the frozen app (portable/next-to-exe, keeps data on the same drive as the app)
      3. <project root>/data — when running from source

    A one-time migration copies settings/logs from the legacy %LOCALAPPDATA%\\PCOptimizer_PRO
    folder so nothing is lost when switching to the new location.
    """
    env = os.environ.get("PCOPTIMIZER_DATA")
    if env:
        root = Path(env).expanduser()
        return _migrate_legacy(root)
    if getattr(sys, "frozen", False):
        root = Path(sys.executable).resolve().parent / "data"
        if _is_writable(root):
            return _migrate_legacy(root)
        # Installed under Program Files — exe folder is not writable without admin.
        root = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / APP_NAME
        return _migrate_legacy(root)
    root = Path(__file__).resolve().parents[2] / "data"
    return _migrate_legacy(root)


def _is_writable(directory: Path) -> bool:
    """True if we can create/write files in *directory* (creating it if needed)."""
    try:
        directory.mkdir(parents=True, exist_ok=True)
        probe = directory / ".write_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False


def _atomic_copy_file(src: Path, dst: Path) -> None:
    """Copy a file through a temp name so a crash cannot leave a partial dst."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(f".{dst.name}.{os.getpid()}.tmp")
    try:
        shutil.copy2(src, tmp)
        with tmp.open("r+b") as f:
            os.fsync(f.fileno())
        tmp.replace(dst)
    except OSError:
        tmp.unlink(missing_ok=True)
        raise


def _atomic_copytree(src: Path, dst: Path) -> None:
    """Stage a directory copy, then swap it in atomically."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(f".{dst.name}.{os.getpid()}.tmp")
    marker = tmp.with_name(f"{tmp.name}.ready")
    backup = dst.with_name(f".{dst.name}.{os.getpid()}.bak")
    if tmp.exists():
        shutil.rmtree(tmp)
    if marker.exists():
        marker.unlink(missing_ok=True)
    if backup.exists():
        shutil.rmtree(backup)
    try:
        shutil.copytree(src, tmp, dirs_exist_ok=True)
        # The marker is written only after the whole tree is staged; recovery
        # can therefore promote a complete temp copy after a crash and discard
        # an incomplete one.
        with marker.open("w", encoding="ascii") as fh:
            fh.write("ready\n")
            fh.flush()
            os.fsync(fh.fileno())
        if dst.exists():
            os.replace(dst, backup)
        try:
            os.replace(tmp, dst)
        except OSError:
            if backup.exists() and not dst.exists():
                os.replace(backup, dst)
            raise
        marker.unlink(missing_ok=True)
        if backup.exists():
            shutil.rmtree(backup, ignore_errors=True)
    except OSError:
        marker.unlink(missing_ok=True)
        shutil.rmtree(tmp, ignore_errors=True)
        if backup.exists() and not dst.exists():
            try:
                os.replace(backup, dst)
            except OSError:
                pass
        raise


def _valid_json_file(path: Path, expected_type: type | tuple[type, ...] | None = None) -> bool:
    if not path.exists():
        return False
    try:
        parsed = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return False
    return expected_type is None or isinstance(parsed, expected_type)


def _quarantine_file(path: Path) -> Path | None:
    stamp = time.strftime("%Y%m%d_%H%M%S")
    base = path.with_name(f"{path.name}.corrupt-{stamp}")
    target = base
    suffix = 1
    while target.exists():
        target = base.with_name(f"{base.name}-{suffix}")
        suffix += 1
    try:
        path.replace(target)
        return target
    except OSError:
        return None


def _quarantine_or_raise(path: Path) -> None:
    if not path.exists():
        return
    if _quarantine_file(path) is None:
        raise OSError(f"cannot move corrupt file aside: {path}")


_migrated_roots: set[str] = set()
_MIGRATED_FILES = (
    "settings.json",
    "optimizer_backup.json",
    "gaming_custom.json",
    "gaming_favorites.json",
    "gaming_history.json",
)
_FILE_SHAPES: dict[str, type] = {
    "settings.json": dict,
    "optimizer_backup.json": dict,
    "gaming_custom.json": list,
    "gaming_favorites.json": list,
    "gaming_history.json": list,
}
_MIGRATED_DIRS = ("logs", "startup_backup")


def _staged_paths(parent: Path, name: str) -> tuple[list[Path], list[Path]]:
    """Return (temp paths, backup paths) left by interrupted staging writes."""
    tmps: list[Path] = []
    baks: list[Path] = []
    prefix = f".{name}."
    try:
        children = list(parent.iterdir())
    except OSError:
        return tmps, baks
    for child in children:
        if not child.name.startswith(prefix):
            continue
        rest = child.name[len(prefix):]
        if rest.endswith(".bak"):
            baks.append(child)
        elif rest.endswith(".tmp"):
            tmps.append(child)
    return tmps, baks


def _newest(paths: list[Path]) -> Path | None:
    if not paths:
        return None

    def mtime(path: Path) -> float:
        try:
            return path.stat().st_mtime
        except OSError:
            return 0.0

    return max(paths, key=mtime)


def _remove_leftover(path: Path) -> bool:
    try:
        if path.is_symlink() or not path.is_dir():
            path.unlink(missing_ok=True)
        else:
            shutil.rmtree(path)
        return True
    except FileNotFoundError:
        return True
    except OSError as e:
        log.warning("cannot remove recovery leftover %s: %s", path, e)
        return False


def _cleanup_staging_artifacts(root: Path, name: str, tmps: list[Path], baks: list[Path]) -> None:
    for bak in baks:
        _remove_leftover(bak)
    for tmp in tmps:
        _remove_leftover(tmp.with_name(f"{tmp.name}.ready"))
        _remove_leftover(tmp)
    prefix = f".{name}."
    try:
        children = list(root.iterdir())
    except OSError as e:
        log.warning("cannot list recovery leftovers in %s: %s", root, e)
        return
    for child in children:
        if child.name.startswith(prefix) and child.name.endswith(".tmp.ready"):
            _remove_leftover(child)


def _file_candidate_rank(path: Path) -> tuple[int, int]:
    try:
        mtime = path.stat().st_mtime_ns
    except OSError:
        mtime = -1
    # On an mtime tie prefer the staged temp (the newer transaction candidate).
    return mtime, int(path.name.endswith(".tmp"))


def _recover_staged_file(root: Path, name: str) -> bool:
    target = root / name
    expected = _FILE_SHAPES.get(name)
    tmps, baks = _staged_paths(root, name)
    if _valid_json_file(target, expected):
        _cleanup_staging_artifacts(root, name, tmps, baks)
        return True
    candidates = [p for p in (*tmps, *baks) if _valid_json_file(p, expected)]
    if candidates:
        chosen = max(candidates, key=_file_candidate_rank)
        if target.exists():
            try:
                _quarantine_or_raise(target)
            except OSError as e:
                log.warning("cannot preserve corrupt %s before recovery: %s", target, e)
                return False
        try:
            os.replace(chosen, target)
        except OSError as e:
            log.warning("cannot restore %s from %s: %s", target, chosen, e)
            return False
        if not _valid_json_file(target, expected):
            log.error("recovered settings file failed validation: %s", target)
            return False
    _cleanup_staging_artifacts(root, name, tmps, baks)
    return True


def _recover_staged_dir(root: Path, name: str) -> bool:
    target = root / name
    tmps, baks = _staged_paths(root, name)
    if not target.exists():
        backups = [p for p in baks if p.is_dir() and not p.is_symlink()]
        ready = [
            tmp
            for tmp in tmps
            if tmp.is_dir()
            and not tmp.is_symlink()
            and tmp.with_name(f"{tmp.name}.ready").exists()
        ]
        chosen = _newest(backups) or _newest(ready)
        if chosen is not None:
            try:
                os.replace(chosen, target)
            except OSError as e:
                log.warning("cannot restore directory %s from %s: %s", target, chosen, e)
                return False
            if not target.exists():
                log.error("recovered directory is missing after replace: %s", target)
                return False
    _cleanup_staging_artifacts(root, name, tmps, baks)
    return True


def _recover_staged_migration(root: Path) -> bool:
    """Finish or roll back atomic swaps interrupted during legacy migration."""
    if not root.exists():
        return True
    ok = True
    for name in _MIGRATED_FILES:
        if not _recover_staged_file(root, name):
            ok = False
    for name in _MIGRATED_DIRS:
        if not _recover_staged_dir(root, name):
            ok = False
    return ok


def _migrate_legacy(root: Path) -> Path:
    """One-time copy of runtime data from the old %LOCALAPPDATA% location into `root`.

    Copies are staged through temp names: a crash or disk-full must never leave
    a partial destination that later runs would skip because it "exists".
    """
    key = str(root)
    if key in _migrated_roots:
        return root
    if not _recover_staged_migration(root):
        log.warning("staged data recovery incomplete for %s; migration deferred", root)
        return root
    legacy_base = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / APP_NAME
    if not legacy_base.exists():
        return root
    try:
        settings_dst = root / "settings.json"
        if not _valid_json_file(settings_dst, dict):
            _quarantine_or_raise(settings_dst)
            legacy_settings = legacy_base / "settings.json"
            if _valid_json_file(legacy_settings, dict):
                _atomic_copy_file(legacy_settings, settings_dst)

        legacy_logs = legacy_base / "logs"
        if legacy_logs.exists() and not (root / "logs").exists():
            _atomic_copytree(legacy_logs, root / "logs")

        for name in (
            "optimizer_backup.json",
            "gaming_custom.json",
            "gaming_favorites.json",
            "gaming_history.json",
        ):
            src = legacy_base / name
            dst = root / name
            expected = _FILE_SHAPES.get(name)
            if _valid_json_file(dst, expected):
                continue
            _quarantine_or_raise(dst)
            if _valid_json_file(src, expected):
                _atomic_copy_file(src, dst)

        legacy_startup = legacy_base / "startup_backup"
        if legacy_startup.exists() and not (root / "startup_backup").exists():
            _atomic_copytree(legacy_startup, root / "startup_backup")
    except OSError as e:
        # Do not mark the root migrated: the next launch should retry.
        log.warning("legacy data migration failed for %s: %s", root, e)
        return root
    _migrated_roots.add(key)
    return root


def default_path() -> Path:
    return data_root() / "settings.json"


class SettingsService:
    def __init__(self, path: Path | str | None = None, data: dict[str, Any] | None = None) -> None:
        self._path = Path(path) if path is not None else default_path()
        self._data: dict[str, Any] = dict(DEFAULTS)
        self.load_error: str | None = None
        if data is not None:
            self.merge(data)
        else:
            self.load()

    @property
    def path(self) -> Path:
        return self._path

    @property
    def data(self) -> dict[str, Any]:
        return dict(self._data)

    def load(self) -> dict[str, Any]:
        self._data = dict(DEFAULTS)
        self.load_error = None
        try:
            raw = self._path.read_text(encoding="utf-8")
        except UnicodeDecodeError as e:
            self.load_error = f"settings file is not valid UTF-8, defaults restored: {e}"
            log.warning("%s (%s)", self.load_error, self._path)
            return self.data
        except OSError:
            return self.data
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as e:
            # Keep the defaults running, but never swallow the problem.
            self.load_error = f"settings file is corrupt, defaults restored: {e}"
            log.warning("%s (%s)", self.load_error, self._path)
            return self.data
        if isinstance(parsed, dict):
            self.merge(parsed)
        return self.data

    def merge(self, values: dict[str, Any]) -> None:
        for key, value in values.items():
            if key in DEFAULTS:
                try:
                    self.set(key, value)
                except SettingsError:
                    continue

    def get(self, key: str) -> Any:
        if key not in DEFAULTS:
            raise SettingsError(f"unknown setting: {key}")
        return self._data[key]

    def set(self, key: str, value: Any) -> None:
        if key not in DEFAULTS:
            raise SettingsError(f"unknown setting: {key}")
        self._data[key] = self._validate(key, value)

    def save(self) -> Path:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(self._data, indent=2, sort_keys=True), encoding="utf-8")
        tmp.replace(self._path)
        return self._path

    def reset(self) -> None:
        self._data = dict(DEFAULTS)

    def is_customized(self) -> bool:
        return any(self._data.get(k) != v for k, v in DEFAULTS.items())

    @staticmethod
    def _validate(key: str, value: Any) -> Any:
        default = DEFAULTS[key]
        if key in CHOICES:
            if not isinstance(value, str):
                raise SettingsError(f"{key} must be one of {CHOICES[key]}")
            normalized = value.strip().upper()
            if normalized not in CHOICES[key]:
                raise SettingsError(f"{key} must be one of {CHOICES[key]}")
            return normalized
        if isinstance(default, bool):
            if not isinstance(value, bool):
                raise SettingsError(f"{key} must be a bool")
            return value
        if isinstance(default, int):
            if isinstance(value, bool) or not isinstance(value, int):
                raise SettingsError(f"{key} must be an int")
            low, high = RANGES.get(key, (-(2**31), 2**31 - 1))
            if not low <= value <= high:
                raise SettingsError(f"{key} must be between {low} and {high}")
            return value
        if isinstance(default, str):
            if not isinstance(value, str):
                raise SettingsError(f"{key} must be a str")
            return value
        raise SettingsError(f"cannot validate {key}")
