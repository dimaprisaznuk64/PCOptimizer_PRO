from __future__ import annotations

import base64
import re
from pathlib import Path

from app.changes import ChangeJournal
from app.restore import (
    STATUS_CANCELLED,
    STATUS_CREATED,
    STATUS_DISABLED,
    STATUS_ERROR,
    STATUS_SKIPPED,
    RestoreError,
    RestorePointService,
)
from app.winpaths import POWERSHELL_PATH, PS_UTF8_PREFIX

_B64_RES = [
    re.compile(r"-EncodedCommand['\"]?,\s*'([A-Za-z0-9+/=]+)'"),
    re.compile(r"-EncodedCommand\s+'([A-Za-z0-9+/=]+)'"),
    re.compile(r"-EncodedCommand\s+([A-Za-z0-9+/=]{20,})"),
]


def _decode_all(args: tuple[str, ...]) -> list[str]:
    """Return every decoded PowerShell layer, outermost first."""
    scripts: list[str] = []
    seen: set[str] = set()

    def collect(text: str) -> None:
        for pattern in _B64_RES:
            for match in pattern.finditer(text):
                token = match.group(1)
                if token in seen:
                    continue
                seen.add(token)
                try:
                    decoded = base64.b64decode(token).decode("utf-16-le")
                except Exception:
                    continue
                scripts.append(decoded)
                collect(decoded)

    if "-EncodedCommand" in args:
        i = args.index("-EncodedCommand")
        token = args[i + 1]
        if token not in seen:
            seen.add(token)
            try:
                decoded = base64.b64decode(token).decode("utf-16-le")
                scripts.append(decoded)
                collect(decoded)
            except Exception:
                pass
    collect(" ".join(args))
    return scripts


def _decode(args: tuple[str, ...]) -> str | None:
    scripts = _decode_all(args)

    # Prefer the innermost script that contains the real restore action.
    for script in reversed(scripts):
        if "Checkpoint-Computer" in script or "Enable-ComputerRestore" in script or "Get-ComputerRestorePoint" in script:
            return script
    return scripts[-1] if scripts else None


class FakeRunner:
    """Emulates powershell + Windows restore points in memory."""

    def __init__(self, *, admin: bool = True) -> None:
        self.admin = admin
        self.points: list[tuple[int, str]] = []
        self.calls: list[tuple[str, ...]] = []
        self.last_script: str | None = None
        self.checkpoint_error = False
        self.checkpoint_code = 1
        self.checkpoint_msg = ""
        self.add_point = True
        self.add_point_on_error = False
        self.error_reports_point = False
        self.uac_cancel = False
        self.enable_disabled = False
        self.enabled = False
        self.freq_error: str | None = None
        self._seq = 100

    def run(self, args, timeout):
        args = tuple(str(a) for a in args)
        self.calls.append(args)
        joined = " ".join(args)

        if self.uac_cancel and "Start-Process" in joined:
            return 1223, "The operation was canceled by the user."
        if "Get-ComputerRestorePoint" in joined:
            return 0, "\n".join(f"{seq}\t{desc}" for seq, desc in self.points)

        script = _decode(args)
        if script is not None and "Checkpoint-Computer" in script:
            self.last_script = script
            if self.checkpoint_error:
                message = self.checkpoint_msg or "Checkpoint failed"
                if self.add_point_on_error:
                    self._seq += 1
                    self.points.append((self._seq, "other process point"))
                if self.error_reports_point and "PCO_RESTORE" in script:
                    self._seq += 1
                    self.points.append((self._seq, "other process point"))
                    return self.checkpoint_code, f"PCO_RESTORE\t{self._seq}\tother process point"
                if "PCO_RESTORE" in script:
                    return self.checkpoint_code, f"PCO_RESTORE\t0\t{message}"
                return self.checkpoint_code, message
            if self.add_point:
                self._seq += 1
                self.points.append((self._seq, "PCOptimizer_PRO test"))
                if self.freq_error:
                    marker = f"PCO_FREQ_ERR\t{self.freq_error}"
                    if "PCO_RESTORE" in script:
                        return 1, f"PCO_RESTORE\t{self._seq}\tPCOptimizer_PRO test\n{marker}"
                    return 1, f"{marker}\nOK"
                if "PCO_RESTORE" in script:
                    return 0, f"PCO_RESTORE\t{self._seq}\tPCOptimizer_PRO test"
                return 0, "OK"
            if "PCO_RESTORE" in script:
                return 0, f"PCO_RESTORE\t0\t{self.checkpoint_msg or 'OK'}"
            return 0, "OK"
        if script is not None and "Enable-ComputerRestore" in script:
            self.last_script = script
            if self.enable_disabled:
                return 1, "system protection is still disabled"
            self.enabled = True
            return 0, "OK"
        return 0, ""

    def make_service(self, journal: ChangeJournal | None = None) -> RestorePointService:
        return RestorePointService(
            run=self.run, is_admin=lambda: self.admin, journal=journal
        )


# ---------- script generation ----------


def test_create_script_contains_required_tokens() -> None:
    script = RestorePointService._build_create_script("PCOptimizer_PRO 'x'", True)
    assert "Checkpoint-Computer" in script
    assert "MODIFY_SETTINGS" in script
    assert "SystemRestorePointCreationFrequency" in script
    assert "'PCOptimizer_PRO ''x'''" in script  # single quotes escaped
    assert "$true" in script


def test_create_script_force_off_omits_frequency_toggle() -> None:
    script = RestorePointService._build_create_script("label", False)
    assert "$false" in script


def test_create_script_does_not_swallow_frequency_restore_failure() -> None:
    script = RestorePointService._build_create_script("label", True)
    assert "-ErrorAction SilentlyContinue" not in script
    assert "frequency restore failed" in script
    assert "PCO_FREQ_ERR" in script
    assert "$readOk" in script
    assert "Set-ItemProperty" in script and "-ErrorAction Stop" in script
    assert "Remove-ItemProperty" in script


def test_create_script_normalizes_label_for_output_protocol() -> None:
    script = RestorePointService._build_create_script("  line\nbreak\tlabel  ", True)
    assert "-Description 'line break label'" in script
    assert "\nbreak\t" not in script

    runner = FakeRunner(admin=False)
    result = runner.make_service().create("  line\nbreak\tlabel  ")
    assert result.ok
    assert result.label == "line break label"


def test_list_script_fails_closed_on_cmdlet_errors() -> None:
    assert RestorePointService._list_script().startswith("$ErrorActionPreference='Stop'; ")


# ---------- list ----------


def test_list_points_parses_output() -> None:
    runner = FakeRunner()
    runner.points = [(509, "Windows Update"), (510, "My point")]
    points = runner.make_service().list_points()
    assert [(p.sequence, p.description) for p in points] == [(509, "Windows Update"), (510, "My point")]


class FailingListRunner(FakeRunner):
    def run(self, args, timeout):
        if "Get-ComputerRestorePoint" in " ".join(str(a) for a in args):
            return 1, "Access denied"
        return super().run(args, timeout)


def test_list_points_reports_errors_instead_of_empty_list() -> None:
    service = FailingListRunner().make_service()
    try:
        service.list_points()
    except RestoreError as exc:
        assert "Access denied" in str(exc)
    else:
        raise AssertionError("list_points() swallowed the PowerShell failure")


def test_create_reports_list_failure() -> None:
    result = FailingListRunner().make_service().create("PCOptimizer_PRO test")
    assert not result.ok
    assert result.status == STATUS_ERROR
    assert "Access denied" in result.message


def test_create_non_admin_does_not_require_unprivileged_list() -> None:
    runner = FailingListRunner(admin=False)
    result = runner.make_service().create("PCOptimizer_PRO test")
    assert result.ok and result.status == STATUS_CREATED
    assert result.sequence == 101


def test_default_powershell_path_is_absolute() -> None:
    service = RestorePointService()
    assert service._ps == POWERSHELL_PATH
    assert service._ps.lower().endswith("powershell.exe")
    assert "System32" in service._ps


def test_elevated_script_uses_configured_powershell_and_utf8() -> None:
    service = RestorePointService(powershell=r"C:\Tools\PowerShell\powershell.exe")
    script = service._elevated_script("Write-Output 'x'")
    decoded = _decode(("-Command", script))
    assert decoded is not None
    assert "Start-Process -FilePath 'C:\\Tools\\PowerShell\\powershell.exe'" in script
    assert PS_UTF8_PREFIX in decoded


def test_elevated_script_forwards_child_output_through_result_file() -> None:
    service = RestorePointService()
    script = service._elevated_script("Write-Output 'x'", r"C:\Temp\pcopt_restore_test.out")
    assert "-RedirectStandardOutput" not in script
    assert "-RedirectStandardError" not in script
    assert "Start-Process" in script and "-Verb RunAs" in script
    assert "Get-Content -LiteralPath 'C:\\Temp\\pcopt_restore_test.out' -Raw -Encoding UTF8" in script
    decoded = _decode(("-Command", script))
    assert decoded is not None
    assert any(
        "[System.IO.File]::WriteAllText('C:\\Temp\\pcopt_restore_test.out'" in layer
        for layer in _decode_all(("-Command", script))
    )


def test_elevated_wrapper_only_maps_native_uac_cancel_to_1223() -> None:
    service = RestorePointService()
    for result_file in (None, r"C:\Temp\pcopt_restore_test.out"):
        script = service._elevated_script("Write-Output 'x'", result_file)
        assert "NativeErrorCode -eq 1223" in script
        assert "HResult -eq -2147023673" in script
        assert "catch { Write-Error $_.Exception.Message; exit 1223 }" not in script


def test_invoke_fallback_cancel_phrase_ignored_on_success() -> None:
    service = RestorePointService(
        run=lambda args, timeout: (0, "PCO_RESTORE\t101\toperation was canceled"),
        is_admin=lambda: False,
    )
    result = service._invoke("Write-Output 'x'", 5.0)
    assert result == (0, "PCO_RESTORE\t101\toperation was canceled")
    assert service._invoke("x", 5.0) is not None

    failing = RestorePointService(
        run=lambda args, timeout: (1, "The operation was canceled by the user."),
        is_admin=lambda: False,
    )
    assert failing._invoke("Write-Output 'x'", 5.0) is None


def test_create_fails_when_new_point_appears_but_checkpoint_failed() -> None:
    admin = FakeRunner(admin=True)
    admin.checkpoint_error = True
    admin.checkpoint_code = 1
    admin.add_point_on_error = True
    result = admin.make_service().create("PCOptimizer_PRO test")
    assert not result.ok
    assert result.status == STATUS_ERROR

    non_admin = FakeRunner(admin=False)
    non_admin.checkpoint_error = True
    non_admin.checkpoint_code = 1
    non_admin.error_reports_point = True
    result = non_admin.make_service().create("PCOptimizer_PRO test")
    assert not result.ok
    assert result.status == STATUS_ERROR


def test_combined_script_reports_new_point_only_when_checkpoint_succeeded() -> None:
    script = FakeRunner(admin=False).make_service()._build_combined_script("label", True)
    assert "if ($new.Count -gt 0 -and $created)" in script
    assert "$created=$false" in script
    checkpoint = script.index("Checkpoint-Computer")
    mark_created = script.index("$created=$true")
    assert mark_created > checkpoint
    assert mark_created < script.index("$after=@()")
    assert script.index("-and $created") > mark_created


# ---------- create ----------


def test_create_admin_creates_point() -> None:
    runner = FakeRunner(admin=True)
    result = runner.make_service().create("PCOptimizer_PRO test")
    assert result.ok
    assert result.status == STATUS_CREATED
    assert result.sequence == 101
    # went straight through powershell, no UAC wrapper
    assert all("Start-Process" not in " ".join(c) for c in runner.calls)


def test_create_point_is_journalled(tmp_path) -> None:
    journal = ChangeJournal(store=tmp_path / "changes.jsonl")
    runner = FakeRunner(admin=True)

    result = runner.make_service(journal).create("PCOptimizer_PRO test")
    assert result.ok

    entry = journal.entries(limit=1)[0]
    assert entry.operation == "restore.point"
    assert entry.outcome == "ok"
    assert entry.source == "optimizer"
    assert entry.restore_point == "101"
    assert "created" in entry.detail


def test_create_non_admin_uses_runas_wrapper() -> None:
    runner = FakeRunner(admin=False)
    result = runner.make_service().create("PCOptimizer_PRO test")
    assert result.ok and result.status == STATUS_CREATED
    assert any("Start-Process" in " ".join(c) and "RunAs" in " ".join(c) for c in runner.calls)


def test_create_reports_frequency_restore_failure_admin() -> None:
    runner = FakeRunner(admin=True)
    runner.freq_error = "Access is denied"
    result = runner.make_service().create("PCOptimizer_PRO test")
    assert not result.ok
    assert result.status == STATUS_ERROR
    assert result.sequence == 101
    assert "Access is denied" in result.message
    assert "101" in result.message
    assert "SystemRestorePointCreationFrequency" in result.message


def test_create_reports_frequency_restore_failure_non_admin() -> None:
    runner = FakeRunner(admin=False)
    runner.freq_error = "Access is denied"
    result = runner.make_service().create("PCOptimizer_PRO test")
    assert not result.ok
    assert result.status == STATUS_ERROR
    assert result.sequence == 101
    assert "Access is denied" in result.message
    assert "SystemRestorePointCreationFrequency" in result.message


def test_create_skipped_when_no_new_point() -> None:
    runner = FakeRunner(admin=True)
    runner.points = [(100, "old point")]
    runner.add_point = False  # Checkpoint "succeeds" but Windows makes no point
    result = runner.make_service().create("PCOptimizer_PRO test")
    assert not result.ok
    assert result.status == STATUS_SKIPPED


def test_create_detects_disabled_protection() -> None:
    runner = FakeRunner(admin=True)
    runner.checkpoint_error = True
    runner.checkpoint_msg = "System Restore is disabled for this drive."
    result = runner.make_service().create("PCOptimizer_PRO test")
    assert not result.ok
    assert result.status == STATUS_DISABLED


def test_create_does_not_misread_enabled_as_disabled() -> None:
    runner = FakeRunner(admin=True)
    runner.add_point = False
    runner.checkpoint_error = True
    runner.checkpoint_code = 0
    runner.checkpoint_msg = "System protection is enabled; no new point was created."
    result = runner.make_service().create("PCOptimizer_PRO test")
    assert not result.ok
    assert result.status == STATUS_SKIPPED


def test_create_script_forces_utf8_console_output() -> None:
    runner = FakeRunner(admin=True)
    assert runner.make_service().create("PCOptimizer_PRO test").ok
    script = next(
        s for s in (_decode(call) for call in runner.calls)
        if s and "Checkpoint-Computer" in s
    )
    assert script.startswith(PS_UTF8_PREFIX)


def test_create_reports_uac_cancel() -> None:
    runner = FakeRunner(admin=False)
    runner.uac_cancel = True
    result = runner.make_service().create("PCOptimizer_PRO test")
    assert not result.ok
    assert result.status == STATUS_CANCELLED


# ---------- enable protection ----------


def test_enable_protection_non_admin() -> None:
    runner = FakeRunner(admin=False)
    result = runner.make_service().enable_protection("C:")
    assert result.ok
    assert runner.enabled
    assert any("Start-Process" in " ".join(c) for c in runner.calls)
    # The script must verify the change actually landed, not just run it.
    assert runner.last_script is not None
    assert "DisableSR" in runner.last_script


def test_enable_protection_reports_still_disabled() -> None:
    # Enable-ComputerRestore returned success but the master switch stayed on:
    # we must report an error instead of a false positive.
    runner = FakeRunner(admin=True)
    runner.enable_disabled = True
    result = runner.make_service().enable_protection("C:")
    assert not result.ok
    assert result.status == STATUS_ERROR
    assert "still disabled" in result.message


def test_non_admin_elevated_output_is_forwarded_to_caller() -> None:
    class RedirectRunner(FakeRunner):
        def run(self, args, timeout):
            joined = " ".join(str(a) for a in args)
            if "Start-Process" in joined and "RunAs" in joined and "Get-Content -LiteralPath" in joined:
                match = re.search(r"Get-Content -LiteralPath '([^']+)' -Raw -Encoding UTF8", joined)
                if match:
                    text = "system protection is still disabled"
                    Path(match.group(1)).write_text(text, encoding="utf-8")
                    return 1, text
                return 1, ""
            return super().run(args, timeout)

    runner = RedirectRunner(admin=False)
    result = runner.make_service().enable_protection("C:")
    assert not result.ok
    assert result.status == STATUS_ERROR
    assert "still disabled" in result.message


def test_enable_protection_rejects_invalid_drive() -> None:
    runner = FakeRunner(admin=True)
    bad = "C:\\'; Remove-Item 'C:\\' -Recurse -Force; '"
    result = runner.make_service().enable_protection(bad)
    assert not result.ok
    assert result.status == STATUS_ERROR
    assert "invalid drive" in result.message
    # The malformed drive must never reach PowerShell.
    assert runner.calls == []


def test_enable_protection_accepts_trailing_slash_and_bare_letter() -> None:
    assert FakeRunner(admin=True).make_service().enable_protection("C:\\").ok
    assert FakeRunner(admin=True).make_service().enable_protection("d:").ok
    assert not FakeRunner(admin=True).make_service().enable_protection("CD:").ok
    assert not FakeRunner(admin=True).make_service().enable_protection("C:\\Windows").ok
