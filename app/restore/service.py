"""PCOptimizer_PRO — Windows System Restore helper.

Creates restore points reliably:
- elevates the ``Checkpoint-Computer`` call in a single UAC prompt (the app
  itself runs non-elevated);
- temporarily lifts the Windows "one restore point per 24 h" throttle
  (``SystemRestorePointCreationFrequency``) and restores the old value;
- verifies the point actually appeared, so we never report a silent no-op as
  success.
"""

from __future__ import annotations

import base64
import ctypes
import re
import subprocess
import tempfile
import time
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from app.changes import ChangeJournal
from app.winpaths import POWERSHELL_PATH, PS_UTF8_PREFIX, decode_process_output

# Status codes returned in RestoreResult.status
STATUS_CREATED = "created"
STATUS_SKIPPED = "skipped"
STATUS_DISABLED = "disabled"
STATUS_CANCELLED = "cancelled"
STATUS_ERROR = "error"

_DRIVE_RE = re.compile(r"^[A-Za-z]:$")

RESTORE_KEY = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\SystemRestore"
FREQUENCY_VALUE = "SystemRestorePointCreationFrequency"

UAC_CANCELLED_CODE = 1223
_RESULT_TOKEN = "PCO_RESTORE"
_FREQ_ERR_TOKEN = "PCO_FREQ_ERR"
_LABEL_MAX = 200
_UAC_HANDLER = (
    "$ex=$_.Exception; while ($ex.InnerException) { $ex=$ex.InnerException }; "
    "$ec=1; "
    "if (($ex -is [System.ComponentModel.Win32Exception] -and $ex.NativeErrorCode -eq 1223) "
    "-or $ex.HResult -eq -2147023673) { $ec=1223 }; "
    "Write-Error $_.Exception.Message; exit $ec"
)

_DISABLED_MARKERS = (
    "system restore is disabled",
    "system protection is disabled",
    "system protection is not enabled",
    "system protection is turned off",
    "protection is not enabled",
    "захист системи вимкнено",
    "системний захист вимкнено",
    "не ввімкнено",
    "не включено",
    "відключено",
    "отключено",
    "отключена",
    "отключен",
)


@dataclass(frozen=True, slots=True)
class RestorePoint:
    sequence: int
    description: str


@dataclass(frozen=True, slots=True)
class RestoreResult:
    ok: bool
    status: str
    message: str = ""
    label: str | None = None
    sequence: int | None = None


class RestoreError(Exception):
    pass


def _b64(script: str) -> str:
    return base64.b64encode(script.encode("utf-16-le")).decode("ascii")


def _freq_error(text: str) -> str | None:
    prefix = _FREQ_ERR_TOKEN + "\t"
    for line in text.splitlines():
        if line.startswith(prefix):
            return line[len(prefix):].strip() or "unknown error"
    return None


def _without_freq_marker(text: str) -> str:
    prefix = _FREQ_ERR_TOKEN + "\t"
    return "\n".join(line for line in text.splitlines() if not line.startswith(prefix)).strip()


def _normalize_label(label: str) -> str:
    # Label is embedded in the PowerShell script and later parsed from a
    # tab/newline-delimited protocol; collapse whitespace and cap the length.
    text = " ".join((label or "").split())[:_LABEL_MAX].strip()
    return text or "PCOptimizer PRO"


class RestorePointService:
    def __init__(
        self,
        *,
        run: Callable[[Sequence[str], float], tuple[int, str]] | None = None,
        is_admin: Callable[[], bool] | None = None,
        powershell: str = POWERSHELL_PATH,
        journal: ChangeJournal | None = None,
    ) -> None:
        self._run = run or self._default_run
        self._is_admin = is_admin or self._default_is_admin
        self._ps = powershell
        self._journal = journal or ChangeJournal.instance()

    # ---------- public ----------

    def list_points(self) -> list[RestorePoint]:
        out = self._run_ps(self._list_script(), 60.0)
        if out is None:
            raise RestoreError("could not start PowerShell to list restore points")
        code, text = out
        if code != 0:
            raise RestoreError(text.strip() or f"Get-ComputerRestorePoint failed with exit {code}")
        points: list[RestorePoint] = []
        for line in text.splitlines():
            line = line.strip()
            if "\t" not in line:
                continue
            seq_raw, desc = line.split("\t", 1)
            try:
                points.append(RestorePoint(int(seq_raw.strip()), desc.strip()))
            except ValueError:
                continue
        return points

    def create(self, label: str, *, force: bool = True) -> RestoreResult:
        label = _normalize_label(label)

        def finish(result: RestoreResult) -> RestoreResult:
            self._journal.try_record(
                operation="restore.point",
                outcome="ok" if result.ok else "error",
                detail=f"{result.status}: {result.message}"[:400],
                source="optimizer",
                target=label,
                restore_point=str(result.sequence or ""),
            )
            return result

        if not self._is_admin():
            # A normal user cannot run Get-ComputerRestorePoint. Capture the
            # before/after point lists inside the SAME elevated PowerShell run,
            # so one UAC prompt is enough and verification stays reliable.
            result = self._invoke(self._build_combined_script(label, force), 240.0)
            if result is None:
                return finish(
                    RestoreResult(
                        False, STATUS_CANCELLED, "cancelled at the UAC prompt", label=label
                    )
                )
            code, text = result
            parsed = self._parse_combined_result(text)
            freq_error = _freq_error(text)
            if parsed is not None:
                seq, message = parsed
                if seq is not None:
                    if freq_error:
                        return finish(
                            RestoreResult(
                                False,
                                STATUS_ERROR,
                                f"restore point #{seq} created, but {FREQUENCY_VALUE} "
                                f"could not be restored: {freq_error}",
                                label=label,
                                sequence=seq,
                            )
                        )
                    if code == 0:
                        return finish(
                            RestoreResult(
                                True, STATUS_CREATED, message or label, label=label, sequence=seq
                            )
                        )
                    return finish(
                        RestoreResult(
                            False,
                            STATUS_ERROR,
                            message or f"exit {code}",
                            label=label,
                            sequence=seq,
                        )
                    )
                lowered = message.lower()
                if any(marker in lowered for marker in _DISABLED_MARKERS):
                    return finish(RestoreResult(False, STATUS_DISABLED, message, label=label))
                if freq_error:
                    return finish(
                        RestoreResult(
                            False,
                            STATUS_ERROR,
                            f"{FREQUENCY_VALUE} could not be restored: {freq_error}",
                            label=label,
                        )
                    )
                if code == 0:
                    return finish(
                        RestoreResult(False, STATUS_SKIPPED, message or "no new restore point", label=label)
                    )
                return finish(
                    RestoreResult(False, STATUS_ERROR, message or f"exit {code}", label=label)
                )
            if any(marker in text.lower() for marker in _DISABLED_MARKERS):
                return finish(RestoreResult(False, STATUS_DISABLED, text.strip(), label=label))
            if freq_error:
                return finish(
                    RestoreResult(
                        False,
                        STATUS_ERROR,
                        f"{FREQUENCY_VALUE} could not be restored: {freq_error}",
                        label=label,
                    )
                )
            return finish(
                RestoreResult(False, STATUS_ERROR, text.strip() or f"exit {code}", label=label)
            )

        try:
            before = {p.sequence for p in self.list_points()}
        except RestoreError as exc:
            return finish(RestoreResult(False, STATUS_ERROR, str(exc), label=label))
        script = self._build_create_script(label, force)
        result = self._invoke(script, 240.0)
        if result is None:
            return finish(
                RestoreResult(
                    False, STATUS_CANCELLED, "cancelled at the UAC prompt", label=label
                )
            )

        code, text = result
        try:
            after_points = self.list_points()
        except RestoreError as exc:
            return finish(RestoreResult(False, STATUS_ERROR, str(exc), label=label))
        new = {p.sequence for p in after_points} - before
        freq_error = _freq_error(text)
        if new:
            seq = max(new)
            if freq_error:
                return finish(
                    RestoreResult(
                        False,
                        STATUS_ERROR,
                        f"restore point #{seq} created, but {FREQUENCY_VALUE} "
                        f"could not be restored: {freq_error}",
                        label=label,
                        sequence=seq,
                    )
                )
            if code == 0:
                detail = next((p.description for p in after_points if p.sequence == seq), label)
                return finish(
                    RestoreResult(True, STATUS_CREATED, detail, label=label, sequence=seq)
                )

        if freq_error:
            detail = _without_freq_marker(text)
            prefix = f"{detail}; " if detail else ""
            return finish(
                RestoreResult(
                    False,
                    STATUS_ERROR,
                    f"{prefix}{FREQUENCY_VALUE} could not be restored: {freq_error}",
                    label=label,
                )
            )
        lowered = text.lower()
        if any(marker in lowered for marker in _DISABLED_MARKERS):
            return finish(RestoreResult(False, STATUS_DISABLED, text.strip(), label=label))
        if code == UAC_CANCELLED_CODE:
            return finish(RestoreResult(False, STATUS_CANCELLED, text.strip(), label=label))
        if code == 0:
            return finish(
                RestoreResult(
                    False, STATUS_SKIPPED, text.strip() or "no new restore point", label=label
                )
            )
        return finish(RestoreResult(False, STATUS_ERROR, text.strip() or f"exit {code}", label=label))

    def enable_protection(self, drive: str = "C:") -> RestoreResult:
        # ``drive`` ends up inside a PowerShell string, so it must be a bare
        # drive letter ("C:") — never arbitrary text.
        letter = (drive or "").strip().rstrip("\\")

        def finish(result: RestoreResult) -> RestoreResult:
            self._journal.try_record(
                operation="restore.protection",
                outcome="ok" if result.ok else "error",
                detail=f"{result.status}: {result.message}"[:400],
                source="optimizer",
                target=letter,
            )
            return result

        if not _DRIVE_RE.match(letter):
            return finish(RestoreResult(False, STATUS_ERROR, f"invalid drive: {drive!r}"))
        # Enable-ComputerRestore can report success while protection stays off.
        # Re-read the master switch (DisableSR) so we never report a no-op as
        # success. If the value is missing we assume it is enabled by default.
        script = (
            "$ErrorActionPreference='Stop'; "
            f"Enable-ComputerRestore -Drive '{letter}\\'; "
            f"$d=(Get-ItemProperty -Path 'HKLM:\\{RESTORE_KEY}' -Name DisableSR -ErrorAction SilentlyContinue).DisableSR; "
            "if ($d -eq 1) { Write-Output 'system protection is still disabled'; exit 1 }; "
            "Write-Output 'OK'"
        )
        result = self._invoke(script, 120.0)
        if result is None:
            return finish(RestoreResult(False, STATUS_CANCELLED, "cancelled at the UAC prompt"))
        code, text = result
        if code == 0:
            return finish(RestoreResult(True, STATUS_CREATED, "system protection enabled"))
        return finish(RestoreResult(False, STATUS_ERROR, text.strip() or f"exit {code}"))

    # ---------- scripts ----------

    @staticmethod
    def _list_script() -> str:
        return (
            "$ErrorActionPreference='Stop'; "
            "Get-ComputerRestorePoint | "
            'ForEach-Object { "$($_.SequenceNumber)`t$($_.Description)" }'
        )

    @staticmethod
    def _create_body(label: str, force: bool) -> str:
        safe = _normalize_label(label).replace("'", "''")
        force_lit = "$true" if force else "$false"
        return (
            "$msg=''; $code=1; $freqErr=''\n"
            f"$key=Join-Path 'HKLM:\\' '{RESTORE_KEY}'\n"
            "$had=$false; $old=$null; $readOk=$true; $created=$false\n"
            f"if ({force_lit}) {{\n"
            "  try {\n"
            "    $item=Get-ItemProperty -Path $key -ErrorAction Stop\n"
            f"    $prop=$item.PSObject.Properties['{FREQUENCY_VALUE}']\n"
            "    if ($null -ne $prop) { $old=$prop.Value; $had=$true }\n"
            "  } catch { $readOk=$false; $freqErr=$_.Exception.Message }\n"
            "}\n"
            f"if ({force_lit} -and -not $readOk) {{\n"
            f"  $msg='cannot read {FREQUENCY_VALUE}: ' + $freqErr; $code=1\n"
            "} else {\n"
            "  try {\n"
            f"    if ({force_lit}) {{ New-ItemProperty -Path $key -Name {FREQUENCY_VALUE} -PropertyType DWord -Value 0 -Force -ErrorAction Stop | Out-Null }}\n"
            f"    Checkpoint-Computer -Description '{safe}' -RestorePointType MODIFY_SETTINGS -ErrorAction Stop\n"
            "    $msg='OK'; $code=0; $created=$true\n"
            "  } catch {\n"
            "    $msg=$_.Exception.Message; $code=1\n"
            "  } finally {\n"
            f"    if ({force_lit}) {{\n"
            "      try {\n"
            "        if ($had) {\n"
            f"          Set-ItemProperty -Path $key -Name {FREQUENCY_VALUE} -Value $old -ErrorAction Stop\n"
            "        } else {\n"
            "          $now=Get-ItemProperty -Path $key -ErrorAction Stop\n"
            f"          if ($null -ne $now.PSObject.Properties['{FREQUENCY_VALUE}']) {{\n"
            f"            Remove-ItemProperty -Path $key -Name {FREQUENCY_VALUE} -ErrorAction Stop\n"
            "          }\n"
            "        }\n"
            "      } catch {\n"
            "        $freqErr=$_.Exception.Message\n"
            "        if ($code -eq 0) { $code=1 }\n"
            "        if ($msg -eq '') { $msg='frequency restore failed: ' + $freqErr } else { $msg=$msg + '; frequency restore failed: ' + $freqErr }\n"
            "      }\n"
            "    }\n"
            "  }\n"
            "}\n"
            f"if ($freqErr -ne '') {{ Write-Output ('{_FREQ_ERR_TOKEN}`t' + $freqErr) }}\n"
        )

    @classmethod
    def _build_create_script(cls, label: str, force: bool) -> str:
        return f"{cls._create_body(label, force)}\nWrite-Output $msg\nexit $code\n"

    def _build_combined_script(self, label: str, force: bool) -> str:
        return (
            "$ErrorActionPreference='Stop'\n"
            "$before=@{}; $beforeOk=$true; $beforeErr=''\n"
            "try { Get-ComputerRestorePoint | ForEach-Object { $before[[int]$_.SequenceNumber]=$true } } "
            "catch { $beforeOk=$false; $beforeErr=$_.Exception.Message }\n"
            f"{self._create_body(label, force)}\n"
            "$after=@(); $afterOk=$true; $afterErr=''\n"
            "try { $after=@(Get-ComputerRestorePoint) } catch { $afterOk=$false; $afterErr=$_.Exception.Message }\n"
            "if (-not $beforeOk) { Write-Output ('PCO_RESTORE`t0`tverification failed: ' + $beforeErr); exit 1 }\n"
            "if (-not $afterOk) { Write-Output ('PCO_RESTORE`t0`tverification failed: ' + $afterErr); exit 1 }\n"
            "$new=@($after | Where-Object { -not $before.ContainsKey([int]$_.SequenceNumber) } | "
            "ForEach-Object { [int]$_.SequenceNumber })\n"
            "if ($new.Count -gt 0 -and $created) {\n"
            "  $seq=($new | Measure-Object -Maximum).Maximum\n"
            "  $desc=($after | Where-Object { [int]$_.SequenceNumber -eq $seq } | "
            "Select-Object -First 1 -ExpandProperty Description)\n"
            "  Write-Output ('PCO_RESTORE`t' + $seq + '`t' + $desc)\n"
            "  exit 0\n"
            "}\n"
            "Write-Output ('PCO_RESTORE`t0`t' + $msg)\n"
            "exit $code\n"
        )

    @staticmethod
    def _parse_combined_result(text: str) -> tuple[int | None, str] | None:
        for line in text.splitlines():
            if not line.startswith(_RESULT_TOKEN + "\t"):
                continue
            parts = line.split("\t", 2)
            raw_seq = parts[1].strip() if len(parts) > 1 else "0"
            message = parts[2].strip() if len(parts) > 2 else ""
            try:
                sequence = int(raw_seq) or None
            except ValueError:
                sequence = None
            return sequence, message
        return None


    def _elevated_script(self, script: str, result_file: str | None = None) -> str:
        encoded = _b64(PS_UTF8_PREFIX + script)
        powershell = self._ps.replace("'", "''")
        if result_file is not None:
            out_path = result_file.replace("'", "''")
            # Run the real script in an elevated child and capture output inside that
            # child process. Start-Process -RedirectStandard* is incompatible with -Verb RunAs.
            child = (
                "$ErrorActionPreference='Continue'; "
                f"$r = & '{powershell}' -NoProfile -ExecutionPolicy Bypass -EncodedCommand '{encoded}' 2>&1 | Out-String; "
                "$code = $LASTEXITCODE; "
                f"[System.IO.File]::WriteAllText('{out_path}', $r, [System.Text.Encoding]::UTF8); "
                "exit $code"
            )
            child_encoded = _b64(child)
            start = (
                f"$p=Start-Process -FilePath '{powershell}' -Verb RunAs -Wait -WindowStyle Hidden "
                f"-ArgumentList @('-NoProfile','-ExecutionPolicy','Bypass','-EncodedCommand','{child_encoded}') -PassThru"
            )
            return (
                "$ErrorActionPreference='Stop'; "
                "try { "
                f"{start}; "
                f"if (Test-Path -LiteralPath '{out_path}') {{ Get-Content -LiteralPath '{out_path}' -Raw -Encoding UTF8 }}; "
                f"Remove-Item -LiteralPath '{out_path}' -ErrorAction SilentlyContinue; "
                "exit $p.ExitCode "
                f"}} catch {{ {_UAC_HANDLER} }}"
            )
        start = (
            f"$p=Start-Process -FilePath '{powershell}' -Verb RunAs -Wait -WindowStyle Hidden "
            f"-ArgumentList @('-NoProfile','-ExecutionPolicy','Bypass','-EncodedCommand','{encoded}') -PassThru"
        )
        return (
            "$ErrorActionPreference='Stop'; "
            "try { "
            f"{start}; "
            "exit $p.ExitCode "
            f"}} catch {{ {_UAC_HANDLER} }}"
        )

    def _invoke(self, script: str, timeout: float) -> tuple[int, str] | None:
        """Run *script* (elevated if needed). Returns (code, output) or None if UAC cancelled."""
        if self._is_admin():
            code, out = self._run(
                (self._ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-EncodedCommand", _b64(PS_UTF8_PREFIX + script)),
                timeout,
            )
            return code, out

        result_path = Path(tempfile.gettempdir()) / f"pcopt_restore_{uuid.uuid4().hex}.out"
        try:
            code, out = self._run(
                (
                    self._ps,
                    "-NoProfile",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-Command",
                    PS_UTF8_PREFIX + self._elevated_script(script, str(result_path)),
                ),
                timeout,
            )
        finally:
            for path in (result_path, result_path.with_suffix(".err")):
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    pass
        # UAC cancel: the wrapper exits with 1223; the message check is only a
        # fallback for lost exit codes — match the precise Start-Process text,
        # not any word "cancel" (which could appear in unrelated output).
        if code == UAC_CANCELLED_CODE or (code != 0 and "operation was canceled" in out.lower()):
            return None
        return code, out

    # ---------- primitives ----------

    def _run_ps(self, script: str, timeout: float) -> tuple[int, str] | None:
        return self._run(
            (self._ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", PS_UTF8_PREFIX + script),
            timeout,
        )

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
        return proc.returncode, decode_process_output((proc.stdout or b"") + (proc.stderr or b""))

    @staticmethod
    def _default_is_admin() -> bool:
        try:
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except (AttributeError, OSError):
            return False


# Reusable helper for the UI: create a timestamped point with a readable label.
def make_label(prefix: str = "PCOptimizer_PRO") -> str:
    return f"{prefix} {time.strftime('%Y-%m-%d %H:%M:%S')}"
