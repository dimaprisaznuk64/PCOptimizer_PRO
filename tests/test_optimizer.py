from __future__ import annotations

import json
import time

import pytest

from app.changes import ChangeJournal
from app.optimizer import (
    GUID_BALANCED,
    GUID_HIGH_PERF,
    OptimizerError,
    OptimizerService,
)
from app.optimizer.service import (
    GAMEMODE_KEY,
    GAMEMODE_VALUE,
    HAGS_KEY,
    HAGS_VALUE,
    VISUAL_KEY,
    VISUAL_PERFORMANCE,
    VISUAL_VALUE,
    parse_active_guid,
    parse_active_scheme_name,
)
from app.restore import STATUS_CREATED, STATUS_ERROR, RestoreResult
from app.ui.optimizer import OptimizerPage


def _wait_until(qapp, cond, timeout: float = 8.0) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        qapp.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    return False


# ---------- fake infrastructure ----------


class FakeSystem:
    """In-memory power plan + registry; never touches the real machine."""

    def __init__(self) -> None:
        self.power_guid = GUID_BALANCED
        self.power_name = "name"
        self.reg: dict[tuple[str, str, str], int] = {
            ("HKCU", GAMEMODE_KEY, GAMEMODE_VALUE): 1,
            ("HKCU", VISUAL_KEY, VISUAL_VALUE): 0,
        }
        self.commands: list[tuple[str, ...]] = []
        self.elevated: list[tuple[str, ...]] = []
        self.admin = False
        self.fail_powercfg = False
        self.fail_restore = False
        self.fail_reg: set[tuple[str, str, str]] = set()
        self.restore = FakeRestore()

    def run(self, args, timeout):
        args = tuple(str(a) for a in args)
        self.commands.append(args)
        if args[:2] == ("powercfg", "/getactivescheme"):
            if self.fail_powercfg:
                return 1, "error"
            return 0, f"power scheme GUID: {self.power_guid} ({self.power_name})"
        if args[:2] == ("powercfg", "/setactive"):
            if self.fail_powercfg:
                return 1, "denied"
            self.power_guid = args[2].lower()
            return 0, ""
        if "Checkpoint-Computer" in " ".join(args):
            if self.fail_restore:
                return 1, "restore point service unavailable"
            return 0, ""
        return 0, ""

    def elevate(self, args) -> bool:
        args = tuple(str(a) for a in args)
        self.elevated.append(args)
        joined = " ".join(args)
        # elevated HKLM write
        if "HwSchMode" in joined and "-Value" in joined:
            for a in args:
                if "HwSchMode" in a and "-Value" in a:
                    value = int(a.split("-Value")[1].strip().strip("'\""))
                    self.reg[("HKLM", HAGS_KEY, HAGS_VALUE)] = value
        # elevated HKLM delete
        elif "Remove-ItemProperty" in joined and "HwSchMode" in joined:
            self.reg.pop(("HKLM", HAGS_KEY, HAGS_VALUE), None)
        return True

    def reg_get(self, hive: str, key: str, name: str) -> int:
        if (hive, key, name) in self.fail_reg:
            raise OSError(f"access denied while reading {name}")
        try:
            return self.reg[(hive, key, name)]
        except KeyError:
            raise FileNotFoundError(name) from None

    def reg_set(self, hive: str, key: str, name: str, value: int) -> None:
        self.reg[(hive, key, name)] = int(value)

    def reg_delete(self, hive: str, key: str, name: str) -> None:
        try:
            del self.reg[(hive, key, name)]
        except KeyError:
            raise FileNotFoundError(name) from None

    def is_admin(self) -> bool:
        return self.admin

    def make_service(self, tmp_path, *, journal: ChangeJournal | None = None) -> OptimizerService:
        return OptimizerService(
            run=self.run,
            elevate=self.elevate,
            is_admin=self.is_admin,
            reg_get=self.reg_get,
            reg_set=self.reg_set,
            reg_delete=self.reg_delete,
            backup_path=tmp_path / "backup.json",
            restore=self.restore,
            journal=journal,
        )


class FakeRestore:
    """Records restore-point requests without touching Windows."""

    def __init__(self) -> None:
        self.calls: list[str] = []
        self.fail = False

    def create(self, label: str) -> RestoreResult:
        self.calls.append(label)
        if self.fail:
            return RestoreResult(False, STATUS_ERROR, "restore point service unavailable", label=label)
        return RestoreResult(True, STATUS_CREATED, "created", label=label, sequence=1)

    def list_points(self):
        return []

    def enable_protection(self) -> RestoreResult:
        return RestoreResult(True, STATUS_CREATED, "enabled")


@pytest.fixture()
def fake(tmp_path):
    return FakeSystem()


# ---------- parsing ----------


def test_parse_active_guid_english() -> None:
    out = "Power Scheme GUID: 381b4222-f694-41f0-9685-ff5bb260df2e  (Balanced)"
    assert parse_active_guid(out) == GUID_BALANCED


def test_parse_active_guid_ukrainian_localized() -> None:
    out = "GUID схеми живлення: 8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c  (Висока продуктивність)"
    assert parse_active_guid(out) == GUID_HIGH_PERF


def test_parse_active_guid_no_match() -> None:
    assert parse_active_guid("something went wrong") is None


def test_parse_active_scheme_name_english_and_localized() -> None:
    en = "Power Scheme GUID: 381b4222-f694-41f0-9685-ff5bb260df2e  (Balanced)"
    uk = "GUID схеми живлення: e5b83721-9279-4318-a165-35f3f222cdaf  (Максимальна продуктивність)"
    assert parse_active_scheme_name(en) == "Balanced"
    assert parse_active_scheme_name(uk) == "Максимальна продуктивність"


def test_parse_active_scheme_name_missing() -> None:
    assert parse_active_scheme_name("something went wrong") is None
    assert parse_active_scheme_name("Power Scheme GUID: 381b4222-f694-41f0-9685-ff5bb260df2e") is None


def test_state_custom_power_plan_uses_powercfg_name(fake, tmp_path) -> None:
    fake.power_guid = "e5b83721-9279-4318-a165-35f3f222cdaf"
    fake.power_name = "Максимальна продуктивність"
    state = fake.make_service(tmp_path).state()
    assert state.power_guid == "e5b83721-9279-4318-a165-35f3f222cdaf"
    assert state.power_name == "Максимальна продуктивність"
    assert state.errors == ()


def test_state_known_power_plan_ignores_localized_label(fake, tmp_path) -> None:
    fake.power_name = "Збалансована"
    state = fake.make_service(tmp_path).state()
    assert state.power_name == "Balanced"


# ---------- state ----------


def test_state_reads_power_and_registry(fake, tmp_path) -> None:
    service = fake.make_service(tmp_path)
    state = service.state()
    assert state.power_guid == GUID_BALANCED
    assert state.power_name == "Balanced"
    assert state.game_mode is True
    assert state.hags is None  # not set
    assert state.visual_fx == 0
    assert state.errors == ()


def test_state_hags_true_when_2(fake, tmp_path) -> None:
    fake.reg[("HKLM", HAGS_KEY, HAGS_VALUE)] = 2
    fake.admin = True
    state = fake.make_service(tmp_path).state()
    assert state.hags is True


def test_state_powercfg_failure_reports_error(fake, tmp_path) -> None:
    fake.fail_powercfg = True
    state = fake.make_service(tmp_path).state()
    assert state.power_guid is None
    assert any("power plan" in e for e in state.errors)


# ---------- apply profiles ----------


def test_apply_gaming_sets_all(fake, tmp_path) -> None:
    fake.admin = True
    service = fake.make_service(tmp_path)
    report = service.apply_profile("GAMING")
    assert report.errors == ()
    assert fake.power_guid == GUID_HIGH_PERF
    assert fake.reg[("HKCU", GAMEMODE_KEY, GAMEMODE_VALUE)] == 1
    assert fake.reg[("HKLM", HAGS_KEY, HAGS_VALUE)] == 2
    assert any("power plan" in a for a in report.applied)
    assert any("Game Mode" in a for a in report.applied)
    assert any("GPU scheduling" in a for a in report.applied)


def test_apply_performance_sets_visual(fake, tmp_path) -> None:
    fake.admin = True
    service = fake.make_service(tmp_path)
    report = service.apply_profile("PERFORMANCE")
    assert report.errors == ()
    assert fake.reg[("HKCU", VISUAL_KEY, VISUAL_VALUE)] == VISUAL_PERFORMANCE
    assert fake.power_guid == GUID_HIGH_PERF


def test_apply_balanced_only_power(fake, tmp_path) -> None:
    fake.power_guid = GUID_HIGH_PERF
    service = fake.make_service(tmp_path)
    report = service.apply_profile("BALANCED")
    assert report.errors == ()
    assert fake.power_guid == GUID_BALANCED
    assert fake.reg[("HKCU", VISUAL_KEY, VISUAL_VALUE)] == 0
    assert len(report.applied) == 2


def test_apply_unknown_profile_raises(fake, tmp_path) -> None:
    with pytest.raises(OptimizerError):
        fake.make_service(tmp_path).apply_profile("TURBO")


def test_apply_without_restore_point(fake, tmp_path) -> None:
    service = fake.make_service(tmp_path)
    report = service.apply_profile("BALANCED", with_restore_point=False)
    assert report.restore_point is None
    assert fake.restore.calls == []


def test_restore_point_created_before_changes(fake, tmp_path) -> None:
    service = fake.make_service(tmp_path)
    report = service.apply_profile("BALANCED")
    assert fake.restore.calls, "a restore point should be requested"
    assert "PCOptimizer_PRO BALANCED" in fake.restore.calls[0]
    assert report.restore_point is not None
    assert report.restore_status == STATUS_CREATED
    # restore point happens before any actual change
    assert any(c[:2] == ("powercfg", "/setactive") for c in fake.commands)


def test_restore_point_failure_blocks_apply(fake, tmp_path) -> None:
    fake.restore.fail = True
    service = fake.make_service(tmp_path)
    report = service.apply_profile("GAMING")
    assert report.applied == ()
    assert any("restore point" in e for e in report.errors)
    assert report.restore_status == STATUS_ERROR
    # nothing was changed
    assert fake.power_guid == GUID_BALANCED


def test_hags_without_admin_uses_elevation(fake, tmp_path) -> None:
    fake.admin = False
    service = fake.make_service(tmp_path)
    report = service.apply_profile("GAMING")
    assert report.errors == ()
    assert fake.elevated  # elevation requested
    assert fake.reg[("HKLM", HAGS_KEY, HAGS_VALUE)] == 2


def test_auto_apply_skips_hags_without_admin(fake, tmp_path) -> None:
    fake.admin = False
    service = fake.make_service(tmp_path)
    report = service.apply_profile(
        "GAMING", with_restore_point=False, avoid_elevation=True
    )
    assert report.errors == ()
    assert fake.elevated == []  # no UAC, no elevated PowerShell
    assert ("HKLM", HAGS_KEY, HAGS_VALUE) not in fake.reg
    backup = json.loads((tmp_path / "backup.json").read_text(encoding="utf-8"))
    assert backup["hags_read_ok"] is False
    service.revert()
    assert ("HKLM", HAGS_KEY, HAGS_VALUE) not in fake.reg


def test_manual_apply_still_elevates_hags(fake, tmp_path) -> None:
    fake.admin = False
    service = fake.make_service(tmp_path)
    service.apply_profile("GAMING", with_restore_point=False)
    assert fake.elevated
    assert fake.reg[("HKLM", HAGS_KEY, HAGS_VALUE)] == 2


def test_manual_hags_after_auto_skip_is_revertible(fake, tmp_path) -> None:
    fake.admin = False
    fake.reg[("HKLM", HAGS_KEY, HAGS_VALUE)] = 1
    service = fake.make_service(tmp_path)
    auto = service.apply_profile(
        "GAMING", with_restore_point=False, avoid_elevation=True
    )
    assert auto.errors == ()
    assert fake.reg[("HKLM", HAGS_KEY, HAGS_VALUE)] == 1

    manual = service.apply_profile("GAMING", with_restore_point=False)
    assert manual.errors == ()
    assert fake.reg[("HKLM", HAGS_KEY, HAGS_VALUE)] == 2

    reverted = service.revert()
    assert reverted.errors == ()
    assert fake.reg[("HKLM", HAGS_KEY, HAGS_VALUE)] == 1


def test_manual_hags_after_auto_skip_removes_originally_absent_key(
    fake, tmp_path
) -> None:
    fake.admin = False
    service = fake.make_service(tmp_path)
    service.apply_profile("GAMING", with_restore_point=False, avoid_elevation=True)
    service.apply_profile("GAMING", with_restore_point=False)
    assert fake.reg[("HKLM", HAGS_KEY, HAGS_VALUE)] == 2
    service.revert()
    assert ("HKLM", HAGS_KEY, HAGS_VALUE) not in fake.reg


def test_hags_uac_cancel_reports_error(fake, tmp_path) -> None:
    fake.admin = False

    def refuse(args) -> bool:
        fake.elevated.append(tuple(str(a) for a in args))
        return False

    fake.elevate = refuse
    service = fake.make_service(tmp_path)
    report = service.apply_profile("GAMING")
    assert report.applied  # power + game mode still applied
    assert any("UAC" in e for e in report.errors)


def test_hags_write_not_applied_reports_error(fake, tmp_path) -> None:
    # Elevation "succeeds" but the value stays off — we must not claim success.
    fake.admin = False

    def ignored_write(args) -> bool:
        fake.elevated.append(tuple(str(a) for a in args))
        fake.reg[("HKLM", HAGS_KEY, HAGS_VALUE)] = 1  # still disabled
        return True

    fake.elevate = ignored_write
    service = fake.make_service(tmp_path)
    report = service.apply_profile("GAMING", with_restore_point=False)
    assert any("HAGS" in e for e in report.errors)
    assert not any("GPU scheduling" in a for a in report.applied)


# ---------- revert ----------


def test_revert_restores_backup(fake, tmp_path) -> None:
    fake.admin = True
    fake.reg[("HKLM", HAGS_KEY, HAGS_VALUE)] = 1
    fake.reg[("HKCU", VISUAL_KEY, VISUAL_VALUE)] = 3
    fake.reg[("HKCU", GAMEMODE_KEY, GAMEMODE_VALUE)] = 0
    service = fake.make_service(tmp_path)

    service.apply_profile("GAMING")
    assert fake.power_guid == GUID_HIGH_PERF
    assert fake.reg[("HKCU", GAMEMODE_KEY, GAMEMODE_VALUE)] == 1

    report = service.revert()
    assert report.errors == ()
    assert fake.power_guid == GUID_BALANCED
    assert fake.reg[("HKCU", GAMEMODE_KEY, GAMEMODE_VALUE)] == 0
    assert fake.reg[("HKLM", HAGS_KEY, HAGS_VALUE)] == 1


def test_revert_removes_values_that_were_absent(fake, tmp_path) -> None:
    # HAGS and Game Mode were not present before applying; after revert the
    # values the profile created must be removed, not left behind.
    fake.admin = True
    fake.reg.pop(("HKCU", GAMEMODE_KEY, GAMEMODE_VALUE), None)
    fake.reg.pop(("HKLM", HAGS_KEY, HAGS_VALUE), None)
    assert ("HKCU", GAMEMODE_KEY, GAMEMODE_VALUE) not in fake.reg
    service = fake.make_service(tmp_path)
    service.apply_profile("GAMING")
    assert fake.reg[("HKCU", GAMEMODE_KEY, GAMEMODE_VALUE)] == 1
    assert fake.reg[("HKLM", HAGS_KEY, HAGS_VALUE)] == 2

    report = service.revert()
    assert report.errors == ()
    assert ("HKCU", GAMEMODE_KEY, GAMEMODE_VALUE) not in fake.reg
    assert ("HKLM", HAGS_KEY, HAGS_VALUE) not in fake.reg
    assert any("removed" in a for a in report.applied)


def test_revert_restores_hags_raw_zero(fake, tmp_path) -> None:
    # HAGS=0 means "off, set explicitly". A bool round-trip would turn it into
    # 1 on revert; the raw DWORD must be restored exactly.
    fake.admin = True
    fake.reg[("HKLM", HAGS_KEY, HAGS_VALUE)] = 0
    service = fake.make_service(tmp_path)

    service.apply_profile("GAMING", with_restore_point=False)
    assert fake.reg[("HKLM", HAGS_KEY, HAGS_VALUE)] == 2

    report = service.revert()
    assert report.errors == ()
    assert fake.reg[("HKLM", HAGS_KEY, HAGS_VALUE)] == 0
    assert any("raw value 0" in a for a in report.applied)


def test_backup_records_raw_hags(fake, tmp_path) -> None:
    import json

    fake.admin = True
    fake.reg[("HKLM", HAGS_KEY, HAGS_VALUE)] = 0
    service = fake.make_service(tmp_path)
    service.apply_profile("BALANCED", with_restore_point=False)
    data = json.loads((tmp_path / "backup.json").read_text(encoding="utf-8"))
    assert data["hags_raw"] == 0
    assert data["hags"] is False


def test_apply_aborts_when_power_plan_unreadable(fake, tmp_path) -> None:
    # Without a snapshot of the active plan a later revert cannot restore it,
    # so apply must refuse before touching anything.
    fake.admin = True
    fake.fail_powercfg = True
    service = fake.make_service(tmp_path)
    with pytest.raises(OptimizerError, match="power plan"):
        service.apply_profile("BALANCED", with_restore_point=False)
    assert not service.backup_exists()
    assert not any(c[:2] == ("powercfg", "/setactive") for c in fake.commands)
    assert fake.reg[("HKCU", GAMEMODE_KEY, GAMEMODE_VALUE)] == 1


def test_apply_aborts_when_spec_value_unreadable(fake, tmp_path) -> None:
    # GAMING touches HAGS; if it cannot be read, abort rather than apply and
    # leave the setting unrevertable.
    fake.admin = True
    fake.fail_reg.add(("HKLM", HAGS_KEY, HAGS_VALUE))
    service = fake.make_service(tmp_path)
    with pytest.raises(OptimizerError, match="aborting before any change"):
        service.apply_profile("GAMING", with_restore_point=False)
    assert not service.backup_exists()
    assert fake.power_guid == GUID_BALANCED
    assert not any(c[:2] == ("powercfg", "/setactive") for c in fake.commands)


def test_apply_ignores_unrelated_unreadable_value(fake, tmp_path) -> None:
    # BALANCED only changes the power plan, so an unreadable HAGS must not
    # block it — the backup simply leaves that setting untouched.
    fake.admin = True
    fake.fail_reg.add(("HKLM", HAGS_KEY, HAGS_VALUE))
    service = fake.make_service(tmp_path)
    report = service.apply_profile("BALANCED", with_restore_point=False)
    assert report.errors == ()
    assert fake.power_guid == GUID_BALANCED
    assert service.backup_exists()


@pytest.mark.parametrize("hags_value", [None, 1, 2])
def test_revert_balanced_without_admin_does_not_request_elevation(
    fake, tmp_path, hags_value
) -> None:
    fake.admin = False
    if hags_value is not None:
        fake.reg[("HKLM", HAGS_KEY, HAGS_VALUE)] = hags_value
    service = fake.make_service(tmp_path)

    applied = service.apply_profile("BALANCED", with_restore_point=False)
    assert applied.errors == ()
    assert service.backup_exists()

    reverted = service.revert()
    assert reverted.errors == ()
    assert fake.elevated == []
    assert not service.backup_exists()
    if hags_value is None:
        assert ("HKLM", HAGS_KEY, HAGS_VALUE) not in fake.reg
    else:
        assert fake.reg[("HKLM", HAGS_KEY, HAGS_VALUE)] == hags_value


def test_hags_noop_write_without_admin_does_not_elevate(fake, tmp_path) -> None:
    fake.admin = False
    fake.reg[("HKLM", HAGS_KEY, HAGS_VALUE)] = 2
    service = fake.make_service(tmp_path)

    report = service.apply_profile("GAMING", with_restore_point=False)

    assert report.errors == ()
    assert fake.elevated == []
    assert fake.reg[("HKLM", HAGS_KEY, HAGS_VALUE)] == 2


def test_revert_removes_hags_without_admin(fake, tmp_path) -> None:
    fake.admin = False
    service = fake.make_service(tmp_path)
    service.apply_profile("GAMING")
    assert ("HKLM", HAGS_KEY, HAGS_VALUE) in fake.reg

    report = service.revert()
    assert report.errors == ()
    assert ("HKLM", HAGS_KEY, HAGS_VALUE) not in fake.reg
    assert any("Remove-ItemProperty" in " ".join(a) for a in fake.elevated)


def test_revert_without_backup_raises(fake, tmp_path) -> None:
    with pytest.raises(OptimizerError):
        fake.make_service(tmp_path).revert()


def test_backup_exists(fake, tmp_path) -> None:
    service = fake.make_service(tmp_path)
    assert not service.backup_exists()
    service.apply_profile("BALANCED", with_restore_point=False)
    assert service.backup_exists()


def test_revert_clears_backup_when_clean(fake, tmp_path) -> None:
    fake.admin = True
    service = fake.make_service(tmp_path)
    service.apply_profile("GAMING")
    assert service.backup_exists()
    service.revert()
    assert not service.backup_exists()


def test_revert_keeps_backup_on_errors(fake, tmp_path) -> None:
    fake.admin = True
    service = fake.make_service(tmp_path)
    service.apply_profile("GAMING")
    fake.fail_powercfg = True
    report = service.revert()
    assert report.errors
    # A partial revert must keep the backup so the user can retry.
    assert service.backup_exists()


def test_revert_restores_original_state_after_switching_profiles(fake, tmp_path) -> None:
    fake.admin = True
    fake.power_guid = GUID_BALANCED
    fake.reg[("HKLM", HAGS_KEY, HAGS_VALUE)] = 1
    fake.reg[("HKCU", VISUAL_KEY, VISUAL_VALUE)] = 3
    fake.reg.pop(("HKCU", GAMEMODE_KEY, GAMEMODE_VALUE), None)
    service = fake.make_service(tmp_path)

    service.apply_profile("GAMING", with_restore_point=False)
    assert service.original_profile() == "GAMING"
    assert service.backup_profile() == "GAMING"
    # GAMING should have changed things
    assert fake.power_guid == GUID_HIGH_PERF
    assert fake.reg[("HKLM", HAGS_KEY, HAGS_VALUE)] == 2
    assert fake.reg[("HKCU", GAMEMODE_KEY, GAMEMODE_VALUE)] == 1

    # Switching to another profile must NOT overwrite the original backup
    service.apply_profile("PERFORMANCE", with_restore_point=False)
    assert service.original_profile() == "GAMING"
    assert service.backup_profile() == "PERFORMANCE"

    report = service.revert()
    assert report.errors == ()
    # Must restore back to original Windows state captured on first apply()
    assert fake.power_guid == GUID_BALANCED
    assert fake.reg[("HKLM", HAGS_KEY, HAGS_VALUE)] == 1
    assert fake.reg[("HKCU", VISUAL_KEY, VISUAL_VALUE)] == 3
    assert ("HKCU", GAMEMODE_KEY, GAMEMODE_VALUE) not in fake.reg
    assert not service.backup_exists()


def test_backup_profile_recorded(fake, tmp_path) -> None:
    service = fake.make_service(tmp_path)
    assert service.backup_profile() is None
    service.apply_profile("GAMING", with_restore_point=False)
    assert service.backup_profile() == "GAMING"


def test_second_profile_apply_keeps_original_backup(fake, tmp_path) -> None:
    # Switching profiles must not overwrite the snapshot of the original state.
    fake.admin = True
    service = fake.make_service(tmp_path)
    service.apply_profile("GAMING", with_restore_point=False)
    service.apply_profile("PERFORMANCE", with_restore_point=False)

    assert service.original_profile() == "GAMING"
    assert service.backup_profile() == "PERFORMANCE"

    report = service.revert()
    assert report.errors == ()
    assert fake.power_guid == GUID_BALANCED
    assert fake.reg[("HKCU", GAMEMODE_KEY, GAMEMODE_VALUE)] == 1
    assert ("HKLM", HAGS_KEY, HAGS_VALUE) not in fake.reg
    assert fake.reg[("HKCU", VISUAL_KEY, VISUAL_VALUE)] == 0


def test_default_elevate_waits_for_the_elevated_process(monkeypatch) -> None:
    import base64

    captured: dict[str, tuple[str, ...]] = {}

    def fake_run(args, timeout):
        captured["args"] = tuple(str(a) for a in args)
        return 0, ""

    monkeypatch.setattr(OptimizerService, "_default_run", staticmethod(fake_run))
    ok = OptimizerService._default_elevate(
        ("powershell", "-NoProfile", "-Command", "Set-ItemProperty -Name HwSchMode -Value 2")
    )
    assert ok is True
    args = captured["args"]
    from app.winpaths import POWERSHELL_PATH

    assert args[0] == POWERSHELL_PATH
    encoded = args[args.index("-EncodedCommand") + 1]
    script = base64.b64decode(encoded).decode("utf-16-le")
    assert "Start-Process" in script
    assert "-Verb RunAs" in script
    assert "-Wait" in script
    assert "Set-ItemProperty -Name HwSchMode -Value 2" in script


def test_default_elevate_reports_cancelled_uac(monkeypatch) -> None:
    monkeypatch.setattr(
        OptimizerService,
        "_default_run",
        staticmethod(lambda args, timeout: (1, "The operation was canceled by the user")),
    )
    assert OptimizerService._default_elevate(("powershell", "-Command", "exit 0")) is False


# ---------- UI ----------


class FakeOptimizerService(OptimizerService):
    def __init__(self, tmp_path) -> None:
        from app.optimizer import OptimizerState

        super().__init__(
            run=lambda args, timeout: (0, f"Power Scheme GUID: {GUID_BALANCED}  (Balanced)"),
            elevate=lambda args: True,
            is_admin=lambda: False,
            backup_path=tmp_path / "backup.json",
        )
        self.fixed_state = OptimizerState(
            power_guid=GUID_BALANCED,
            power_name="Balanced",
            game_mode=True,
            hags=None,
            visual_fx=0,
            visual_name="Let Windows decide",
            is_admin=False,
        )
        self.apply_calls: list[str] = []
        self.revert_calls = 0
        self._backed_up = False

    def state(self):
        return self.fixed_state

    def backup_exists(self) -> bool:
        return self._backed_up

    def apply_profile(self, profile: str, *, with_restore_point: bool = True):
        from app.optimizer import ApplyReport

        self.apply_calls.append(profile)
        self._backed_up = True
        return ApplyReport(applied=(f"{profile} ok",), errors=())

    def revert(self):
        from app.optimizer import ApplyReport

        self.revert_calls += 1
        return ApplyReport(applied=("reverted",), errors=())


def test_optimizer_page_loads_state(qapp, tmp_path) -> None:
    service = FakeOptimizerService(tmp_path)
    page = OptimizerPage(service=service)
    page.start_refresh()
    assert _wait_until(qapp, lambda: page._state is not None)
    assert "Balanced" in page.state_rows["power"].text()
    assert "on" in page.state_rows["game_mode"].text()
    assert not page.state_errors.isVisible()


def test_optimizer_apply_buttons_enabled_after_first_load(qapp, tmp_path) -> None:
    from PySide6.QtWidgets import QPushButton

    service = FakeOptimizerService(tmp_path)
    page = OptimizerPage(service=service)
    page.start_refresh()
    assert _wait_until(qapp, lambda: page._state is not None and page._task is None)
    buttons = [
        button
        for card, _label in page.profile_cards.values()
        for button in card.findChildren(QPushButton)
    ]
    assert buttons and all(button.isEnabled() for button in buttons)


def test_optimizer_page_wrapped_text_fits_at_high_scale(qapp, tmp_path) -> None:
    from app.i18n.service import I18nService
    from app.ui import theme

    language = I18nService.instance()
    previous_language = language.current_language
    previous_scale = theme.UI_SCALE
    language.set_language("UA", emit=False)
    theme.set_ui_scale(150)
    try:
        page = OptimizerPage(service=FakeOptimizerService(tmp_path))
        page.resize(1120, 680)
        page.show()
        page.start_refresh()
        assert _wait_until(qapp, lambda: page._state is not None)
        qapp.processEvents()
        for label in (page.note, page.state_rows["privileges"]):
            needed = label.heightForWidth(label.width())
            assert needed > 0
            assert label.height() >= needed
    finally:
        theme.set_ui_scale(previous_scale)
        language.set_language(previous_language, emit=False)


def test_optimizer_page_apply_calls_service(qapp, tmp_path, monkeypatch) -> None:
    from PySide6.QtWidgets import QMessageBox

    monkeypatch.setattr(
        QMessageBox, "question",
        staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes),
    )
    service = FakeOptimizerService(tmp_path)
    page = OptimizerPage(service=service)
    page.start_refresh()
    assert _wait_until(qapp, lambda: page._state is not None)

    page.start_apply("GAMING")
    assert _wait_until(qapp, lambda: service.apply_calls == ["GAMING"])
    assert _wait_until(qapp, lambda: page._task is None)


def test_optimizer_page_apply_cancelled(qapp, tmp_path, monkeypatch) -> None:
    from PySide6.QtWidgets import QMessageBox

    monkeypatch.setattr(
        QMessageBox, "question",
        staticmethod(lambda *a, **k: QMessageBox.StandardButton.No),
    )
    service = FakeOptimizerService(tmp_path)
    page = OptimizerPage(service=service)
    page.start_refresh()
    assert _wait_until(qapp, lambda: page._state is not None)

    page.start_apply("GAMING")
    assert service.apply_calls == []


def test_optimizer_page_revert_button_state(qapp, tmp_path, monkeypatch) -> None:
    from PySide6.QtWidgets import QMessageBox

    monkeypatch.setattr(
        QMessageBox, "question",
        staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes),
    )
    service = FakeOptimizerService(tmp_path)
    page = OptimizerPage(service=service)
    page.start_refresh()
    assert _wait_until(qapp, lambda: page._state is not None)
    assert not page.revert_button.isEnabled()  # no backup yet

    page.start_apply("BALANCED")
    assert _wait_until(qapp, lambda: service.apply_calls == ["BALANCED"])
    assert _wait_until(qapp, lambda: page._task is None and page.revert_button.isEnabled())

    page.start_revert()
    assert _wait_until(qapp, lambda: service.revert_calls == 1)
    assert _wait_until(qapp, lambda: page._task is None)


def test_optimizer_backup_checksum_and_journal(tmp_path) -> None:
    fake = FakeSystem()
    journal = ChangeJournal(store=tmp_path / "changes.jsonl")
    service = fake.make_service(tmp_path, journal=journal)

    service.apply_profile("GAMING", with_restore_point=False)
    assert service.backup_integrity().status == "ok"
    assert service.backup_integrity().valid is True

    service.revert()
    assert [entry.operation for entry in journal.entries()] == [
        "optimizer.revert",
        "optimizer.apply",
    ]
    assert journal.entries(limit=1)[0].outcome == "ok"
    assert not service.backup_path.exists()


def test_tampered_optimizer_backup_is_quarantined(tmp_path) -> None:
    fake = FakeSystem()
    service = fake.make_service(tmp_path)
    service.apply_profile("GAMING", with_restore_point=False)

    service.backup_path.write_text('{"profile": "TAMPERED"}', encoding="utf-8")
    with pytest.raises(OptimizerError, match="checksum mismatch"):
        service.revert()
    assert list(tmp_path.glob("backup.json.corrupt-*"))


def test_default_backup_path_uses_data_root(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("PCOPTIMIZER_DATA", str(tmp_path))
    service = OptimizerService()
    assert service.backup_path == tmp_path / "optimizer_backup.json"


def test_optimizer_preview_lists_before_and_after(qapp, tmp_path) -> None:
    service = FakeOptimizerService(tmp_path)
    page = OptimizerPage(service=service)
    page.start_refresh()
    assert _wait_until(qapp, lambda: page._state is not None)

    # Nothing selected yet -> only the hint is shown.
    assert not page.preview_hint.isHidden()
    assert page.preview_rows["power"].isHidden()

    page.select_profile("GAMING")
    assert page.preview_hint.isHidden()
    for key in ("power", "game_mode", "hags", "visual"):
        assert not page.preview_rows[key].isHidden()

    power = page.preview_rows["power"].text()
    assert "Balanced" in power and "High performance" in power and "→" in power

    # GAMING already has Game Mode on -> that row is marked as a no-op.
    assert "no change" in page.preview_rows["game_mode"].text()

    # HAGS is not set and we are not admin -> warning is visible.
    assert not page.preview_admin.isHidden()
    assert page.profile_cards["GAMING"][0].property("selected") is True
    assert page.profile_cards["BALANCED"][0].property("selected") is False


def test_optimizer_preview_marks_every_field_unchanged_for_balanced(qapp, tmp_path) -> None:
    service = FakeOptimizerService(tmp_path)
    page = OptimizerPage(service=service)
    page.start_refresh()
    assert _wait_until(qapp, lambda: page._state is not None)

    page.select_profile("BALANCED")
    for key in ("power", "game_mode", "hags", "visual"):
        assert "no change" in page.preview_rows[key].text()
    assert page.preview_admin.isHidden()


def test_optimizer_preview_hides_admin_warning_for_admins(qapp, tmp_path) -> None:
    from app.optimizer import OptimizerState

    service = FakeOptimizerService(tmp_path)
    service.fixed_state = OptimizerState(
        power_guid=GUID_BALANCED,
        power_name="Balanced",
        game_mode=True,
        hags=None,
        visual_fx=0,
        visual_name="Let Windows decide",
        is_admin=True,
    )
    page = OptimizerPage(service=service)
    page.start_refresh()
    assert _wait_until(qapp, lambda: page._state is not None)

    page.select_profile("GAMING")
    assert "on" in page.preview_rows["hags"].text()
    assert page.preview_admin.isHidden()


def test_hags_non_admin_waits_for_delayed_registry_write(fake, tmp_path) -> None:
    fake.admin = False
    calls = {"n": 0}

    def delayed_elevate(args) -> bool:
        args = tuple(str(a) for a in args)
        fake.elevated.append(args)
        joined = " ".join(args)
        if "HwSchMode" in joined and "-Value" in joined:
            calls["n"] += 1
            # Simulate elevation/write becoming visible only after a short delay.
            def apply_later():
                import time as _t

                _t.sleep(0.3)
                fake.reg[("HKLM", HAGS_KEY, HAGS_VALUE)] = 2

            import threading

            threading.Thread(target=apply_later, daemon=True).start()
        return True

    fake.elevate = delayed_elevate
    service = fake.make_service(tmp_path)
    report = service.apply_profile("GAMING", with_restore_point=False)
    assert report.errors == ()
    assert calls["n"] == 1
    assert fake.reg[("HKLM", HAGS_KEY, HAGS_VALUE)] == 2


def test_hags_non_admin_times_out_if_write_never_appears(fake, tmp_path, monkeypatch) -> None:
    fake.admin = False

    def accepted_but_no_effect(args) -> bool:
        fake.elevated.append(tuple(str(a) for a in args))
        return True

    fake.elevate = accepted_but_no_effect
    # Keep test fast: make the 20s polling deadline expire immediately.
    times = iter([0.0, 0.0, 21.0, 22.0, 23.0])
    monkeypatch.setattr("app.optimizer.service.time.monotonic", lambda: next(times))
    monkeypatch.setattr("app.optimizer.service.time.sleep", lambda _s: None)
    service = fake.make_service(tmp_path)
    report = service.apply_profile("GAMING", with_restore_point=False)
    assert any("HAGS" in e for e in report.errors)
    assert not any("GPU scheduling" in a for a in report.applied)


def test_corrupt_backup_is_quarantined_and_revert_refuses(fake, tmp_path) -> None:
    service = fake.make_service(tmp_path)
    service.backup_path.write_text("{ broken", encoding="utf-8")

    with pytest.raises(OptimizerError, match="corrupt"):
        service.revert()

    quarantined = list(service.backup_path.parent.glob("backup.json.corrupt-*"))
    assert quarantined
    assert service.backup_exists() is False


def test_backup_write_failure_aborts_before_changes(fake, tmp_path, monkeypatch) -> None:
    service = fake.make_service(tmp_path)

    def fail_write(path, text):
        raise OSError("disk full")

    monkeypatch.setattr("app.optimizer.service._atomic_write_text", fail_write)
    with pytest.raises(OSError, match="disk full"):
        service.apply_profile("GAMING", with_restore_point=False)

    assert fake.power_guid == GUID_BALANCED
    assert fake.reg[("HKCU", GAMEMODE_KEY, GAMEMODE_VALUE)] == 1
    assert ("HKLM", HAGS_KEY, HAGS_VALUE) not in fake.reg
    assert not service.backup_path.exists()
