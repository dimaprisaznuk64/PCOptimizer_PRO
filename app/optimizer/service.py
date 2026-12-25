from __future__ import annotations

import ctypes
import json
import os
import re
import subprocess
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from app.changes import (
    ChangeJournal,
    ChecksumResult,
    checksum_path,
    file_sha256,
    verify_checksum,
    write_checksum,
)
from app.restore import STATUS_CREATED, RestorePointService, RestoreResult
from app.settings import data_root
from app.winpaths import POWERSHELL_PATH, PS_UTF8_PREFIX, decode_process_output

GUID_BALANCED = "381b4222-f694-41f0-9685-ff5bb260df2e"
GUID_HIGH_PERF = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"
GUID_ULTIMATE = "e9a42b02-d5df-448d-aa00-03f14749eb61"
GUID_POWER_SAVER = "9596fb26-9850-41fd-ac3e-f7c3c00afd4b"

PLAN_NAMES = {
    GUID_BALANCED: "Balanced",
    GUID_HIGH_PERF: "High performance",
    GUID_ULTIMATE: "Ultimate performance",
    GUID_POWER_SAVER: "Power saver",
}

GAMEMODE_KEY = r"Software\Microsoft\GameBar"
GAMEMODE_VALUE = "AutoGameModeEnabled"

HAGS_KEY = r"SYSTEM\CurrentControlSet\Control\GraphicsDrivers"
HAGS_VALUE = "HwSchMode"

VISUAL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Explorer\VisualEffects"
VISUAL_VALUE = "VisualFXSetting"

VISUAL_DEFAULT = 0
VISUAL_PERFORMANCE = 2
VISUAL_APPEARANCE = 3

VISUAL_NAMES = {
    VISUAL_DEFAULT: "Let Windows decide",
    VISUAL_PERFORMANCE: "Adjust for best performance",
    VISUAL_APPEARANCE: "Adjust for best appearance",
}

PROFILES: dict[str, dict[str, object]] = {
    "BALANCED": {
        "description": "Everyday profile: stock power plan and Windows defaults.",
        "power": GUID_BALANCED,
        "visual": VISUAL_DEFAULT,
    },
    "GAMING": {
        "description": "High performance power plan, Game Mode on, HAGS on.",
        "power": GUID_HIGH_PERF,
        "game_mode": True,
        "hags": True,
    },
    "PERFORMANCE": {
        "description": "High performance power plan and best-performance visual effects.",
        "power": GUID_HIGH_PERF,
        "visual": VISUAL_PERFORMANCE,
        "hags": True,
    },
}

_GUID_RE = re.compile(
    r"([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})"
)


def _outcome(applied: Sequence[str], errors: Sequence[str]) -> str:
    if errors:
        return "warn" if applied else "error"
    return "ok"


def _atomic_write_text(path: Path, text: str) -> None:
    """Write JSON state atomically so a crash can never leave a half file."""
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


class OptimizerError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class OptimizerState:
    power_guid: str | None
    power_name: str
    game_mode: bool | None
    hags: bool | None
    visual_fx: int | None
    visual_name: str
    is_admin: bool
    errors: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ApplyReport:
    applied: tuple[str, ...]
    errors: tuple[str, ...]
    restore_point: str | None = None
    restore_status: str | None = None


def parse_active_guid(output: str) -> str | None:
    match = _GUID_RE.search(output)
    return match.group(1).lower() if match else None


def parse_active_scheme_name(output: str) -> str | None:
    """Return the power scheme display name shown in ``powercfg`` output."""
    match = _GUID_RE.search(output)
    if not match:
        return None
    tail = output[match.end():]
    line = tail.splitlines()[0] if tail else ""
    left = line.find("(")
    right = line.rfind(")")
    if left == -1 or right <= left + 1:
        return None
    name = " ".join(line[left + 1:right].split())
    return name or None


class OptimizerService:
    def __init__(
        self,
        *,
        run: Callable[[Sequence[str], float], tuple[int, str]] | None = None,
        elevate: Callable[[Sequence[str]], bool] | None = None,
        is_admin: Callable[[], bool] | None = None,
        reg_get: Callable[[str, str, str], int] | None = None,
        reg_set: Callable[[str, str, str, int], None] | None = None,
        reg_delete: Callable[[str, str, str], None] | None = None,
        backup_path: str | Path | None = None,
        restore: RestorePointService | None = None,
        journal: ChangeJournal | None = None,
    ) -> None:
        self._run = run or self._default_run
        self._elevate = elevate or self._default_elevate
        self._is_admin = is_admin or self._default_is_admin
        self._reg_get = reg_get or self._default_reg_get
        self._reg_set = reg_set or self._default_reg_set
        self._reg_delete = reg_delete or self._default_reg_delete
        self._journal = journal or ChangeJournal.instance()
        self._restore = restore or RestorePointService(
            run=self._run, is_admin=self._is_admin, journal=self._journal
        )
        self.backup_path = Path(backup_path) if backup_path else (
            data_root() / "optimizer_backup.json"
        )

    # ---------- state ----------

    def state(self) -> OptimizerState:
        errors: list[str] = []
        power_guid, power_label = self._active_power_scheme()
        if power_guid is None:
            errors.append("cannot read active power plan")
        game_mode, game_err = self._reg_get_dword("HKCU", GAMEMODE_KEY, GAMEMODE_VALUE)
        if game_err:
            errors.append(game_err)
        game_mode_bool = None if game_mode is None else bool(game_mode)
        hags_raw, hags_err = self._reg_get_dword("HKLM", HAGS_KEY, HAGS_VALUE)
        if hags_err:
            errors.append(hags_err)
        hags = None if hags_raw is None else hags_raw == 2
        visual, visual_err = self._reg_get_dword("HKCU", VISUAL_KEY, VISUAL_VALUE)
        if visual_err:
            errors.append(visual_err)
        power_name = PLAN_NAMES.get(power_guid or "") or power_label or "Unknown"
        return OptimizerState(
            power_guid=power_guid,
            power_name=power_name,
            game_mode=game_mode_bool,
            hags=hags,
            visual_fx=visual,
            visual_name=VISUAL_NAMES.get(visual if visual is not None else VISUAL_DEFAULT, "Custom"),
            is_admin=self._is_admin(),
            errors=tuple(errors),
        )

    def _active_power_scheme(self) -> tuple[str | None, str | None]:
        code, out = self._run(("powercfg", "/getactivescheme"), 15.0)
        if code != 0:
            return None, None
        return parse_active_guid(out), parse_active_scheme_name(out)

    # ---------- apply ----------

    def apply_profile(
        self,
        profile: str,
        *,
        with_restore_point: bool = True,
        avoid_elevation: bool = False,
    ) -> ApplyReport:
        spec = PROFILES.get(profile.upper())
        if spec is None:
            raise OptimizerError(f"unknown profile {profile}")

        # Automatic (game-triggered) application must never pop a UAC prompt.
        # HAGS needs administrator rights, so when elevation is not allowed and
        # we are not elevated already, skip it and mark it as "do not touch on
        # revert" in the backup. The rest of the profile is HKCU/powercfg only.
        skip_hags = bool(avoid_elevation and "hags" in spec and not self._is_admin())

        restore_label: str | None = None
        restore_status: str | None = None
        if with_restore_point:
            result = self.create_restore_point(f"PCOptimizer_PRO {profile}")
            restore_status = result.status
            if not result.ok:
                error = f"restore point {result.status}: {result.message}"
                self._journal.try_record(
                    operation="optimizer.apply",
                    outcome="error",
                    detail=f"{profile.upper()}: {error}",
                    source="optimizer",
                    target=profile.upper(),
                    restore_point=restore_label or "",
                )
                return ApplyReport(
                    applied=(),
                    errors=(error,),
                    restore_point=None,
                    restore_status=result.status,
                )
            restore_label = result.label
            restore_status = STATUS_CREATED

        self._save_backup(profile, spec, skip_hags=skip_hags)

        applied: list[str] = []
        errors: list[str] = []

        if "power" in spec:
            guid = str(spec["power"])
            code, out = self._run(("powercfg", "/setactive", guid), 15.0)
            if code == 0:
                applied.append(f"power plan → {PLAN_NAMES.get(guid, guid)}")
            else:
                errors.append(f"powercfg failed: {out.strip() or code}")

        if "game_mode" in spec:
            target = bool(spec["game_mode"])
            try:
                self._reg_set_dword("HKCU", GAMEMODE_KEY, GAMEMODE_VALUE, 1 if target else 0)
                applied.append(f"Game Mode → {'on' if target else 'off'}")
            except OptimizerError as e:
                errors.append(str(e))

        if "hags" in spec and not skip_hags:
            target = bool(spec["hags"])
            try:
                self._set_hags(target)
                applied.append(f"hardware-accelerated GPU scheduling → {'on' if target else 'off'}")
            except OptimizerError as e:
                errors.append(str(e))

        if "visual" in spec:
            target_raw = spec["visual"]
            visual_target = int(target_raw) if isinstance(target_raw, (int, str)) else 0
            try:
                self._reg_set_dword("HKCU", VISUAL_KEY, VISUAL_VALUE, visual_target)
                applied.append(f"visual effects → {VISUAL_NAMES.get(visual_target, visual_target)}")
            except OptimizerError as e:
                errors.append(str(e))

        self._journal.try_record(
            operation="optimizer.apply",
            outcome=_outcome(applied, errors),
            detail=(
                f"{profile.upper()}: {len(applied)} applied, {len(errors)} errors; "
                "; ".join((*applied, *errors))[:400]
            ),
            source="optimizer",
            target=profile.upper(),
            backup=str(self.backup_path),
            backup_sha256=file_sha256(self.backup_path) or "",
            restore_point=restore_label or "",
        )
        return ApplyReport(
            applied=tuple(applied),
            errors=tuple(errors),
            restore_point=restore_label,
            restore_status=restore_status,
        )

    def revert(self) -> ApplyReport:
        try:
            backup = self._load_backup()
        except OptimizerError as exc:
            self._journal.try_record(
                operation="optimizer.revert",
                outcome="error",
                detail=str(exc),
                source="optimizer",
                backup=str(self.backup_path),
            )
            raise
        if backup is None:
            message = "no backup available — nothing to revert"
            self._journal.try_record(
                operation="optimizer.revert",
                outcome="error",
                detail=message,
                source="optimizer",
                backup=str(self.backup_path),
            )
            raise OptimizerError(message)
        backup_hash = file_sha256(self.backup_path) or ""
        applied: list[str] = []
        errors: list[str] = []

        guid = backup.get("power_guid")
        if guid:
            code, out = self._run(("powercfg", "/setactive", str(guid)), 15.0)
            if code == 0:
                applied.append(f"power plan → {PLAN_NAMES.get(str(guid), str(guid))}")
            else:
                errors.append(f"powercfg failed: {out.strip() or code}")

        game_mode = backup.get("game_mode")
        if backup.get("game_mode_read_ok", True):
            try:
                if game_mode is None:
                    self._reg_delete_value("HKCU", GAMEMODE_KEY, GAMEMODE_VALUE)
                    applied.append("Game Mode → removed (was unset)")
                elif isinstance(game_mode, bool):
                    self._reg_set_dword("HKCU", GAMEMODE_KEY, GAMEMODE_VALUE, 1 if game_mode else 0)
                    applied.append(f"Game Mode → {'on' if game_mode else 'off'}")
            except OptimizerError as e:
                errors.append(str(e))

        hags = backup.get("hags")
        hags_raw = backup.get("hags_raw")
        if backup.get("hags_read_ok", True):
            try:
                if isinstance(hags_raw, int) and not isinstance(hags_raw, bool):
                    # Restore the exact DWORD that was there before (0/1/2),
                    # not a bool round-trip that would turn 0 into 1.
                    self._write_hags(hags_raw)
                    applied.append(
                        f"hardware-accelerated GPU scheduling → raw value {hags_raw}"
                    )
                elif hags is None:
                    self._delete_hags()
                    applied.append("hardware-accelerated GPU scheduling → removed (was unset)")
                elif isinstance(hags, bool):
                    self._set_hags(hags)
                    applied.append(f"hardware-accelerated GPU scheduling → {'on' if hags else 'off'}")
            except OptimizerError as e:
                errors.append(str(e))

        visual = backup.get("visual_fx")
        if backup.get("visual_fx_read_ok", True):
            try:
                if visual is None:
                    self._reg_delete_value("HKCU", VISUAL_KEY, VISUAL_VALUE)
                    applied.append("visual effects → removed (was unset)")
                elif isinstance(visual, int):
                    self._reg_set_dword("HKCU", VISUAL_KEY, VISUAL_VALUE, visual)
                    applied.append(f"visual effects → {VISUAL_NAMES.get(visual, visual)}")
            except OptimizerError as e:
                errors.append(str(e))

        if not errors:
            # Everything restored cleanly — drop the backup so "revert available"
            # (and the Gaming page's active state) reflects reality, not history.
            self._clear_backup()

        self._journal.try_record(
            operation="optimizer.revert",
            outcome=_outcome(applied, errors),
            detail=f"{len(applied)} restored, {len(errors)} errors",
            source="optimizer",
            target=str(backup.get("last_profile") or backup.get("profile") or ""),
            backup=str(self.backup_path),
            backup_sha256=backup_hash,
        )
        return ApplyReport(applied=tuple(applied), errors=tuple(errors))

    def create_restore_point(self, description: str) -> RestoreResult:
        label = f"{description} {time.strftime('%Y-%m-%d %H:%M:%S')}"
        return self._restore.create(label)

    def restore_points(self) -> list:
        return self._restore.list_points()

    def enable_system_protection(self) -> RestoreResult:
        return self._restore.enable_protection()

    def backup_exists(self) -> bool:
        """True only when a readable backup exists — never advertise a corrupt one."""
        try:
            return self._load_backup() is not None
        except OptimizerError:
            return False

    def backup_integrity(self) -> ChecksumResult:
        """Checksum status for the current optimizer backup."""
        return verify_checksum(self.backup_path)

    def backup_profile(self) -> str | None:
        """Profile applied most recently while a backup exists (e.g. 'GAMING')."""
        try:
            backup = self._load_backup()
        except OptimizerError:
            return None
        if not backup:
            return None
        profile = backup.get("last_profile") or backup.get("profile")
        return str(profile) if profile else None

    def original_profile(self) -> str | None:
        """Profile under whose first apply the original Windows state was captured."""
        try:
            backup = self._load_backup()
        except OptimizerError:
            return None
        if not backup:
            return None
        profile = backup.get("profile")
        return str(profile) if profile else None

    # ---------- backup ----------

    def _save_backup(
        self,
        profile: str | None = None,
        spec: dict[str, object] | None = None,
        *,
        skip_hags: bool = False,
    ) -> None:
        # The backup represents the state *before our first change*. Keeping the
        # first snapshot means switching profiles twice still restores the
        # original Windows settings instead of the intermediate ones.
        existing = self._load_backup()
        if existing is not None:
            # Never overwrite the original snapshot captured on the very first
            # apply(). Only track which profile was applied most recently while
            # changes are in effect so the UI can reflect the active state.
            updated = dict(existing)
            metadata_changed = bool(profile and existing.get("last_profile") != profile)
            if metadata_changed:
                updated["last_profile"] = profile
            # An automatic apply may have skipped HAGS before it was ever
            # touched. When a later manual apply now changes HAGS, capture its
            # still-original value so revert() can restore it.
            hags_capture = bool(
                spec and "hags" in spec and not skip_hags and not existing.get("hags_read_ok", True)
            )
            if hags_capture:
                current_hags, hags_err = self._reg_get_dword(
                    "HKLM", HAGS_KEY, HAGS_VALUE
                )
                if hags_err is not None:
                    raise OptimizerError(
                        f"{hags_err} — aborting before any change so revert stays possible"
                    )
                updated.update(
                    hags=None if current_hags is None else current_hags == 2,
                    hags_raw=current_hags,
                    hags_read_ok=True,
                )
            if metadata_changed or hags_capture:
                try:
                    self._write_backup(updated)
                except OSError as exc:
                    if hags_capture:
                        raise OptimizerError(
                            f"cannot update backup before changing HAGS: {exc}"
                        ) from exc
                    # The original snapshot is still intact; a missing
                    # "last_profile" hint is cosmetic, not an undo failure.
            return
        state = self.state()
        _gm, gm_err = self._reg_get_dword("HKCU", GAMEMODE_KEY, GAMEMODE_VALUE)
        hags_raw, hags_err = self._reg_get_dword("HKLM", HAGS_KEY, HAGS_VALUE)
        _vis, vis_err = self._reg_get_dword("HKCU", VISUAL_KEY, VISUAL_VALUE)
        # Refuse to change anything we could not snapshot: otherwise revert()
        # would silently skip that setting and leave the machine modified.
        if state.power_guid is None:
            raise OptimizerError(
                "cannot read the active power plan — aborting before any change "
                "so revert stays possible"
            )
        for key, err in (
            ("game_mode", gm_err),
            ("hags", hags_err),
            ("visual", vis_err),
        ):
            if skip_hags and key == "hags":
                continue
            if spec and key in spec and err is not None:
                raise OptimizerError(f"{err} — aborting before any change")
        data = {
            "ts": time.time(),
            "profile": profile,
            "last_profile": profile,
            "power_guid": state.power_guid,
            "game_mode": state.game_mode,
            # Whether the setting could be read at all. A value that was absent
            # (read ok, value None) must be removed on revert, not left behind;
            # a value that could not be read is left untouched to stay safe.
            "game_mode_read_ok": gm_err is None,
            "hags": state.hags,
            # Raw DWORD so revert can restore 0 exactly instead of 1.
            "hags_raw": hags_raw,
            # False means "never touched this setting" — revert() leaves it
            # alone. Used when automatic application skips HAGS (no admin).
            "hags_read_ok": (hags_err is None) and not skip_hags,
            "visual_fx": state.visual_fx,
            "visual_fx_read_ok": vis_err is None,
        }
        self._write_backup(data)

    def _write_backup(self, data: dict) -> None:
        _atomic_write_text(self.backup_path, json.dumps(data, indent=2))
        try:
            write_checksum(self.backup_path)
        except OSError:
            # Never leave a stale sidecar: a legacy backup without a checksum
            # remains usable, while a wrong checksum would quarantine it.
            checksum_path(self.backup_path).unlink(missing_ok=True)

    def _load_backup(self) -> dict | None:
        if not self.backup_path.exists():
            return None
        check = verify_checksum(self.backup_path)
        if not check.valid:
            quarantine = self._quarantine_backup()
            hint = f" (saved as {quarantine})" if quarantine else ""
            raise OptimizerError(
                f"backup checksum {check.status}: {check.detail}{hint} — refusing to revert "
                "from unverifiable data"
            )
        try:
            data = json.loads(self.backup_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            quarantine = self._quarantine_backup()
            hint = f" (saved as {quarantine})" if quarantine else ""
            raise OptimizerError(f"backup file is corrupt: {e}{hint}") from e
        if not isinstance(data, dict):
            quarantine = self._quarantine_backup()
            hint = f" (saved as {quarantine})" if quarantine else ""
            raise OptimizerError(f"backup file is corrupt: unexpected content{hint}")
        return data

    def _quarantine_backup(self) -> str | None:
        stamp = time.strftime("%Y%m%d_%H%M%S")
        target = self.backup_path.with_name(f"{self.backup_path.name}.corrupt-{stamp}")
        try:
            self.backup_path.replace(target)
            try:
                checksum_path(self.backup_path).replace(
                    target.with_name(f"{target.name}.sha256")
                )
            except OSError:
                pass
            return str(target)
        except OSError:
            return None

    def _clear_backup(self) -> None:
        for path in (self.backup_path, checksum_path(self.backup_path)):
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass

    # ---------- primitives ----------

    def _set_hags(self, enabled: bool) -> None:
        self._write_hags(2 if enabled else 1)

    def _write_hags(self, value: int) -> None:
        if self._reg_get_dword("HKLM", HAGS_KEY, HAGS_VALUE) == (value, None):
            return
        if self._is_admin():
            self._reg_set_dword("HKLM", HAGS_KEY, HAGS_VALUE, value)
        else:
            script = PS_UTF8_PREFIX + (
                f"Set-ItemProperty -Path 'HKLM:{os.sep}{HAGS_KEY}' "
                f"-Name {HAGS_VALUE} -Value {value}"
            )
            ok = self._elevate(
                (POWERSHELL_PATH, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script)
            )
            if not ok:
                raise OptimizerError("HAGS change was cancelled at the UAC prompt")
        # An elevated process can exit 0 without the write actually landing
        # (e.g. denied by policy). Even after -Wait, registry propagation can
        # lag briefly, so poll before declaring success.
        deadline = time.monotonic() + 20.0
        while True:
            current, err = self._reg_get_dword("HKLM", HAGS_KEY, HAGS_VALUE)
            if err is None and current == value:
                return
            if time.monotonic() >= deadline:
                if err is None and current is not None and current != value:
                    raise OptimizerError(
                        f"HAGS change did not apply (expected {value}, found {current})"
                    )
                if err is not None:
                    raise OptimizerError(f"HAGS change could not be verified: {err}")
                raise OptimizerError("HAGS change did not apply in time")
            time.sleep(0.5)

    def _delete_hags(self) -> None:
        if self._reg_get_dword("HKLM", HAGS_KEY, HAGS_VALUE) == (None, None):
            return
        if self._is_admin():
            self._reg_delete_value("HKLM", HAGS_KEY, HAGS_VALUE)
            return
        script = PS_UTF8_PREFIX + (
            f"Remove-ItemProperty -Path 'HKLM:{os.sep}{HAGS_KEY}' "
            f"-Name {HAGS_VALUE} -ErrorAction SilentlyContinue"
        )
        ok = self._elevate(
            (POWERSHELL_PATH, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script)
        )
        if not ok:
            raise OptimizerError("HAGS restore was cancelled at the UAC prompt")
        # Wait for the elevated removal to become visible.
        deadline = time.monotonic() + 20.0
        while True:
            current, err = self._reg_get_dword("HKLM", HAGS_KEY, HAGS_VALUE)
            if err is None and current is None:
                return
            if time.monotonic() >= deadline:
                if err is None and current is not None:
                    raise OptimizerError(
                        f"HAGS restore did not apply (value still {current})"
                    )
                if err is not None:
                    raise OptimizerError(f"HAGS restore could not be verified: {err}")
                raise OptimizerError("HAGS restore did not apply in time")
            time.sleep(0.5)

    def _reg_get_dword(self, hive: str, key: str, name: str) -> tuple[int | None, str | None]:
        try:
            return int(self._reg_get(hive, key, name)), None
        except FileNotFoundError:
            return None, None
        except OSError as e:
            return None, f"cannot read {name}: {e}"

    def _reg_set_dword(self, hive: str, key: str, name: str, value: int) -> None:
        try:
            self._reg_set(hive, key, name, int(value))
        except OSError as e:
            raise OptimizerError(f"cannot write {name}: {e}") from e

    def _reg_delete_value(self, hive: str, key: str, name: str) -> None:
        try:
            self._reg_delete(hive, key, name)
        except FileNotFoundError:
            pass  # already absent — nothing to remove
        except OSError as e:
            raise OptimizerError(f"cannot remove {name}: {e}") from e

    @staticmethod
    def _default_reg_get(hive: str, key: str, name: str) -> int:
        import winreg

        root = winreg.HKEY_CURRENT_USER if hive == "HKCU" else winreg.HKEY_LOCAL_MACHINE
        with winreg.OpenKey(root, key, 0, winreg.KEY_READ) as handle:
            data, _vtype = winreg.QueryValueEx(handle, name)
        return int(data)

    @staticmethod
    def _default_reg_set(hive: str, key: str, name: str, value: int) -> None:
        import winreg

        root = winreg.HKEY_CURRENT_USER if hive == "HKCU" else winreg.HKEY_LOCAL_MACHINE
        with winreg.CreateKeyEx(root, key, 0, winreg.KEY_SET_VALUE) as handle:
            winreg.SetValueEx(handle, name, 0, winreg.REG_DWORD, int(value))

    @staticmethod
    def _default_reg_delete(hive: str, key: str, name: str) -> None:
        import winreg

        root = winreg.HKEY_CURRENT_USER if hive == "HKCU" else winreg.HKEY_LOCAL_MACHINE
        with winreg.OpenKey(root, key, 0, winreg.KEY_SET_VALUE) as handle:
            winreg.DeleteValue(handle, name)

    @staticmethod
    def _default_run(args: Sequence[str], timeout: float) -> tuple[int, str]:
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            proc = subprocess.run(
                list(args),
                capture_output=True,
                text=False,
                timeout=timeout,
                creationflags=creationflags,
            )
        except (OSError, subprocess.TimeoutExpired) as e:
            return 1, str(e)
        out = decode_process_output((proc.stdout or b"") + (proc.stderr or b""))
        return proc.returncode, out

    @staticmethod
    def _default_elevate(args: Sequence[str]) -> bool:
        import base64

        def ps_quote(value: str) -> str:
            return "'" + value.replace("'", "''") + "'"

        # ShellExecuteW ("runas") returns immediately, so the caller could read
        # the registry before the elevated process wrote it. Start-Process -Wait
        # blocks until the elevated process has really finished (or UAC was
        # cancelled, which makes the script fail).
        command_line = subprocess.list2cmdline([str(a) for a in args[1:]])
        inner = PS_UTF8_PREFIX + (
            f"$p = Start-Process -FilePath {ps_quote(str(args[0]))} "
            f"-ArgumentList {ps_quote(command_line)} -Verb RunAs -Wait -PassThru; "
            "exit $p.ExitCode"
        )
        encoded = base64.b64encode(inner.encode("utf-16-le")).decode("ascii")
        code, _out = OptimizerService._default_run(
            (POWERSHELL_PATH, "-NoProfile", "-ExecutionPolicy", "Bypass", "-EncodedCommand", encoded),
            180.0,
        )
        return code == 0

    @staticmethod
    def _default_is_admin() -> bool:
        try:
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except (AttributeError, OSError):
            return False
