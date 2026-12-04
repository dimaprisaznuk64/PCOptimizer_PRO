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
    wait_timeout_s: int = DEFAULT_WAIT_S,
) -> str:
    """Return the PowerShell helper that waits for *pid* then installs quietly."""
    installer_text = str(installer)
    if not installer_text.lower().endswith(".exe"):
        raise InstallError("installer must be an .exe file")
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        raise InstallError("invalid process id")
    arguments = ", ".join(_ps_literal(arg) for arg in SILENT_ARGS)
    timeout = max(1, int(wait_timeout_s))
    lines = [
        "$ErrorActionPreference = 'SilentlyContinue'",
        f"$targetPid = {pid}",
        f"$timeoutSec = {timeout}",
        "$proc = Get-Process -Id $targetPid -ErrorAction SilentlyContinue",
        "if ($proc) { [void]$proc.WaitForExit($timeoutSec * 1000) }",
        f"Start-Process -FilePath {_ps_literal(installer_text)} -ArgumentList {arguments} -Wait",
    ]
    if relaunch is not None:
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
        resolved, pid, relaunch=relaunch, wait_timeout_s=wait_timeout_s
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
    "DEFAULT_WAIT_S",
    "InstallError",
    "SCRIPT_NAME",
    "SILENT_ARGS",
    "build_updater_script",
    "launch_installer",
    "updater_script_path",
]
