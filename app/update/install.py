"""One-click installer launch for the self-update flow.

The running application cannot overwrite its own executable, so a small
detached PowerShell helper waits for this process to exit, runs the verified
installer silently, and optionally relaunches the freshly updated build.
"""

from __future__ import annotations

import os
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.settings import data_root
from app.winpaths import POWERSHELL_PATH

SILENT_ARGS = ("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART")
DEFAULT_WAIT_S = 120
SCRIPT_NAME = "pcopt_apply_update.ps1"
# Inno Setup identity: the uninstall key is "<AppId>_is1" and holds
# InstallLocation, which is the only reliable way to find the freshly
# installed exe when the install directory differs from the current one.
APP_ID = "{7B4E2A1C-9D3F-4F6B-A2E8-5C1D0F3A6B21}"
APP_EXE_NAME = "PCOptimizer_PRO.exe"


class InstallError(RuntimeError):
    pass


def _ps_literal(value: str) -> str:
    """Quote a value as a PowerShell single-quoted string literal."""
    return "'" + value.replace("'", "''") + "'"


def build_updater_script(
    installer: str | Path,
    pid: int,
    *,
    relaunch: str | Path | None = None,
    app_id: str | None = None,
    app_exe: str = APP_EXE_NAME,
    wait_timeout_s: int = DEFAULT_WAIT_S,
) -> str:
    """Return the PowerShell helper that waits for *pid* then installs quietly.

    When *app_id* is given the helper relaunches the exe at the installer's own
    ``InstallLocation`` (read from the uninstall registry key), so the newly
    installed build is started even if it lives in a different folder. If that
    lookup fails it falls back to *relaunch* (the current executable path).
    """
    installer_text = str(installer)
    if not installer_text.lower().endswith(".exe"):
        raise InstallError("installer must be an .exe file")
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        raise InstallError("invalid process id")
    arguments = ", ".join(_ps_literal(arg) for arg in SILENT_ARGS)
    timeout = max(1, int(wait_timeout_s))
    lines = [
        "$ErrorActionPreference = 'Stop'",
        f"$targetPid = {pid}",
        f"$timeoutSec = {timeout}",
        "$proc = Get-Process -Id $targetPid -ErrorAction SilentlyContinue",
        "if ($proc) {",
        "    $null = $proc.WaitForExit($timeoutSec * 1000)",
        "    $stillRunning = Get-Process -Id $targetPid -ErrorAction SilentlyContinue",
        "    if ($stillRunning) { exit 124 }",
        "}",
        f"$p = Start-Process -FilePath {_ps_literal(installer_text)} -ArgumentList {arguments} -Wait -PassThru",
        "if ($null -eq $p -or $p.ExitCode -ne 0) {",
        "    $code = if ($null -eq $p) { 1 } else { [int]$p.ExitCode }",
        "    exit $code",
        "}",
    ]
    if app_id is not None or relaunch is not None:
        lines.append("$launched = $false")
    if app_id is not None:
        key = (
            "HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\"
            f"{app_id}_is1"
        )
        lines += [
            f"$uninstall = {_ps_literal(key)}",
            "$location = (Get-ItemProperty -Path $uninstall -ErrorAction SilentlyContinue).InstallLocation",
            "if ($location) {",
            f"    $exe = Join-Path $location {_ps_literal(app_exe)}",
            "    if (Test-Path -LiteralPath $exe) { Start-Process -FilePath $exe; $launched = $true }",
            "}",
        ]
    if relaunch is not None:
        if app_id is not None:
            lines.append("if (-not $launched) {")
            lines.append(f"    Start-Process -FilePath {_ps_literal(str(relaunch))}")
            lines.append("}")
        else:
            lines.append(f"Start-Process -FilePath {_ps_literal(str(relaunch))}")
    return "\r\n".join(lines) + "\r\n"


def updater_script_path(directory: str | Path | None = None) -> Path:
    root = Path(directory) if directory is not None else data_root() / "updates"
    return root / SCRIPT_NAME


def _resolve_within(path: Path, root: Path) -> Path:
    resolved = path.resolve()
    root_resolved = root.resolve()
    if resolved != root_resolved and root_resolved not in resolved.parents:
        raise InstallError("installer is outside the trusted downloads folder")
    return resolved


def launch_installer(
    installer: str | Path,
    *,
    pid: int,
    relaunch: str | Path | None = None,
    app_id: str | None = None,
    app_exe: str = APP_EXE_NAME,
    spawn: Callable[..., Any] | None = None,
    updates_dir: str | Path | None = None,
    wait_timeout_s: int = DEFAULT_WAIT_S,
) -> Path:
    """Spawn a detached helper to install *installer* after this process exits.

    Returns the path of the helper script. *spawn* is injectable for tests.
    """
    if os.name != "nt":
        raise InstallError("automatic install is only supported on Windows")
    candidate = Path(installer)
    if candidate.suffix.lower() != ".exe":
        raise InstallError("installer must be an .exe file")
    if not candidate.is_file():
        raise InstallError("installer file was not found")
    root = Path(updates_dir) if updates_dir is not None else data_root() / "updates"
    resolved = _resolve_within(candidate, root)

    script = build_updater_script(
        resolved,
        pid,
        relaunch=relaunch,
        app_id=app_id,
        app_exe=app_exe,
        wait_timeout_s=wait_timeout_s,
    )
    script_path = updater_script_path(root)
    try:
        script_path.parent.mkdir(parents=True, exist_ok=True)
        # utf-8-sig so Windows PowerShell 5.1 detects UTF-8 paths correctly.
        script_path.write_text(script, encoding="utf-8-sig")
    except OSError as exc:
        raise InstallError(f"could not write the updater script: {exc}") from exc

    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(
        subprocess, "CREATE_NEW_PROCESS_GROUP", 0
    )
    command = [
        POWERSHELL_PATH,
        "-NoProfile",
        "-NonInteractive",
        "-ExecutionPolicy",
        "Bypass",
        "-WindowStyle",
        "Hidden",
        "-File",
        str(script_path),
    ]
    runner = spawn or subprocess.Popen
    try:
        runner(command, creationflags=flags, close_fds=True)
    except OSError as exc:
        raise InstallError(f"could not start the updater: {exc}") from exc
    return script_path


__all__ = [
    "APP_EXE_NAME",
    "APP_ID",
    "DEFAULT_WAIT_S",
    "InstallError",
    "SCRIPT_NAME",
    "SILENT_ARGS",
    "build_updater_script",
    "launch_installer",
    "updater_script_path",
]
