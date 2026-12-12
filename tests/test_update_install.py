from __future__ import annotations

import pytest

from app.update.install import (
    APP_EXE_NAME,
    APP_ID,
    DEFAULT_WAIT_S,
    SCRIPT_NAME,
    SILENT_ARGS,
    InstallError,
    build_updater_script,
    launch_installer,
    updater_script_path,
)
from app.winpaths import POWERSHELL_PATH


def _installer(tmp_path, name: str = "setup.exe"):
    updates = tmp_path / "updates"
    updates.mkdir()
    path = updates / name
    path.write_bytes(b"MZ")
    return updates, path


def test_build_updater_script_waits_then_installs(tmp_path) -> None:
    _, installer = _installer(tmp_path)
    script = build_updater_script(installer, 4242, wait_timeout_s=30, relaunch="C:/app/app.exe")
    assert "$targetPid = 4242" in script
    assert "$timeoutSec = 30" in script
    assert "$proc.WaitForExit($timeoutSec * 1000)" in script
    assert "Get-Process -Id $targetPid" in script
    assert "exit 124" in script
    assert f"'{installer}'" in script
    for arg in SILENT_ARGS:
        assert f"'{arg}'" in script
    assert "-Wait -PassThru" in script
    assert "ExitCode" in script
    assert "'C:/app/app.exe'" in script


def test_build_updater_script_relaunches_installed_location_with_fallback(
    tmp_path,
) -> None:
    _, installer = _installer(tmp_path)
    script = build_updater_script(
        installer,
        7,
        app_id=APP_ID,
        app_exe=APP_EXE_NAME,
        relaunch="C:/old/app.exe",
    )
    uninstall = (
        "HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\"
        f"{APP_ID}_is1"
    )
    assert f"'{uninstall}'" in script
    assert "InstallLocation" in script
    assert f"Join-Path $location '{APP_EXE_NAME}'" in script
    assert "Test-Path -LiteralPath $exe" in script
    # Falls back to the current exe only when the installed one is missing.
    assert "if (-not $launched) {" in script
    assert "'C:/old/app.exe'" in script


def test_build_updater_script_app_id_without_relaunch(tmp_path) -> None:
    _, installer = _installer(tmp_path)
    script = build_updater_script(installer, 7, app_id=APP_ID)
    assert "InstallLocation" in script
    assert "$launched = $false" in script
    assert "if (-not $launched)" not in script


def test_build_updater_script_without_relaunch(tmp_path) -> None:
    _, installer = _installer(tmp_path)
    script = build_updater_script(installer, 10)
    assert f"$timeoutSec = {DEFAULT_WAIT_S}" in script
    assert "Start-Process -FilePath 'C:/app/app.exe'" not in script
    assert script.endswith("\r\n")


def test_build_updater_script_escapes_single_quotes(tmp_path) -> None:
    updates, _ = _installer(tmp_path)
    installer = updates / "o'brien.exe"
    installer.write_bytes(b"MZ")
    script = build_updater_script(installer, 5)
    assert "o''brien.exe" in script


def test_build_updater_script_rejects_non_exe(tmp_path) -> None:
    with pytest.raises(InstallError):
        build_updater_script(tmp_path / "setup.msi", 5)


@pytest.mark.parametrize("pid", [0, -1, True])
def test_build_updater_script_rejects_bad_pid(tmp_path, pid) -> None:
    _, installer = _installer(tmp_path)
    with pytest.raises(InstallError):
        build_updater_script(installer, pid)


def test_launch_installer_rejects_missing_file(tmp_path) -> None:
    with pytest.raises(InstallError):
        launch_installer(tmp_path / "updates" / "nope.exe", pid=10, updates_dir=tmp_path / "updates")


def test_launch_installer_rejects_non_exe(tmp_path) -> None:
    updates, _ = _installer(tmp_path)
    other = updates / "setup.msi"
    other.write_bytes(b"x")
    with pytest.raises(InstallError):
        launch_installer(other, pid=10, updates_dir=updates)


def test_launch_installer_rejects_outside_updates_dir(tmp_path) -> None:
    updates, _ = _installer(tmp_path)
    outside = tmp_path / "elsewhere.exe"
    outside.write_bytes(b"MZ")
    with pytest.raises(InstallError):
        launch_installer(outside, pid=10, updates_dir=updates)


def test_launch_installer_writes_script_and_spawns_detached(tmp_path) -> None:
    updates, installer = _installer(tmp_path)
    calls: list[tuple[list[str], dict]] = []

    def spawn(command, **kwargs):
        calls.append((list(command), kwargs))

    script_path = launch_installer(
        installer,
        pid=123,
        relaunch="C:/app/app.exe",
        spawn=spawn,
        updates_dir=updates,
        wait_timeout_s=15,
    )

    assert script_path == updates / SCRIPT_NAME
    raw = script_path.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    text = script_path.read_text(encoding="utf-8-sig")
    assert "$targetPid = 123" in text
    assert "$timeoutSec = 15" in text
    assert str(installer) in text

    assert len(calls) == 1
    command, kwargs = calls[0]
    assert command[0] == POWERSHELL_PATH
    assert "-NoProfile" in command
    assert "-File" in command
    assert command[-1] == str(script_path)
    assert kwargs["creationflags"] != 0
    assert kwargs["close_fds"] is True


def test_launch_installer_wraps_spawn_errors(tmp_path) -> None:
    updates, installer = _installer(tmp_path)

    def spawn(*_args, **_kwargs):
        raise OSError("denied")

    with pytest.raises(InstallError, match="denied"):
        launch_installer(installer, pid=1, spawn=spawn, updates_dir=updates)


def test_updater_script_path_uses_directory(tmp_path) -> None:
    assert updater_script_path(tmp_path) == tmp_path / SCRIPT_NAME
