from __future__ import annotations

import time

import pytest

from app.gaming import DetectedGame, GamingError, GamingService
from app.gaming.service import _find_exe, default_steam_roots
from app.i18n import tr
from app.optimizer import ApplyReport, OptimizerService
from app.ui.gaming import GamingPage


def _wait_until(qapp, cond, timeout: float = 8.0) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        qapp.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    return False


# ---------- helpers ----------


def _make_steam(tmp_path, games: dict[str, list[str]]) -> None:
    for folder, exes in games.items():
        game_dir = tmp_path / "steamapps" / "common" / folder
        game_dir.mkdir(parents=True)
        for exe in exes:
            (game_dir / exe).write_bytes(b"MZ")


def _write_manifest(root, appid: str, name: str, installdir: str) -> None:
    steamapps = root / "steamapps"
    steamapps.mkdir(parents=True, exist_ok=True)
    (steamapps / f"appmanifest_{appid}.acf").write_text(
        '"AppState"\n'
        "{\n"
        f'\t"appid"\t\t"{appid}"\n'
        f'\t"name"\t\t"{name}"\n'
        f'\t"installdir"\t\t"{installdir}"\n'
        "}\n",
        encoding="utf-8",
    )


class FakeOptimizer(OptimizerService):
    def __init__(self, tmp_path) -> None:
        super().__init__(backup_path=tmp_path / "opt_backup.json")
        self.apply_calls: list[tuple[str, bool]] = []
        self.avoid_elevation = False
        self.revert_calls = 0
        self.fail_restore = False
        self.fail_all = False
        self.fail_revert = False

    def apply_profile(
        self,
        profile: str,
        *,
        with_restore_point: bool = True,
        avoid_elevation: bool = False,
    ) -> ApplyReport:
        self.apply_calls.append((profile, with_restore_point))
        self.avoid_elevation = avoid_elevation
        if self.fail_restore:
            return ApplyReport(applied=(), errors=("restore point failed: nope",))
        if self.fail_all:
            return ApplyReport(applied=(), errors=("powercfg failed",))
        return ApplyReport(applied=("power plan → High performance", "Game Mode → on"), errors=())

    def revert(self) -> ApplyReport:
        self.revert_calls += 1
        if self.fail_restore:
            raise RuntimeError("no backup")
        if self.fail_revert:
            return ApplyReport(applied=(), errors=("registry write failed",))
        return ApplyReport(applied=("power plan → Balanced",), errors=())


def _service(
    tmp_path, *, fake_opt=None, roots=None, running=None, popen=None, running_cache_s=0.0
) -> GamingService:
    return GamingService(
        steam_roots=lambda: list(roots or []),
        custom_store=tmp_path / "custom.json",
        profile_store=tmp_path / "profiles.json",
        mode_store=tmp_path / "mode.json",
        optimizer=fake_opt or FakeOptimizer(tmp_path),
        running_names=lambda: list(running or []),
        popen=popen,
        running_cache_s=running_cache_s,
    )


# ---------- detection ----------


def test_detect_known_games_from_steam(tmp_path) -> None:
    _make_steam(tmp_path, {"PUBG": ["TslGame.exe"], "dota 2": ["dota2.exe"]})
    service = _service(tmp_path, roots=[str(tmp_path)])
    games = {g.id: g for g in service.detect()}
    assert games["pubg"].installed is True
    assert games["pubg"].location.endswith("TslGame.exe")
    assert games["dota2"].installed is True
    assert games["cs2"].installed is False
    # installed games sorted first
    assert service.detect()[0].installed is True


def test_detect_missing_steam_dir(tmp_path) -> None:
    service = _service(tmp_path, roots=[str(tmp_path / "nope")])
    games = service.detect()
    assert all(not g.installed for g in games if g.source == "Steam")


def test_detect_running_flag(tmp_path) -> None:
    _make_steam(tmp_path, {"Counter-Strike Global Offensive": ["cs2.exe"]})
    service = _service(tmp_path, roots=[str(tmp_path)], running=["cs2.exe", "chrome.exe"])
    games = {g.id: g for g in service.detect()}
    assert games["cs2"].running is True
    assert games["pubg"].running is False


def test_detect_scans_all_steam_manifests(tmp_path) -> None:
    _make_steam(
        tmp_path,
        {
            "Hogwarts Legacy": ["HogwartsLegacy.exe", "UnityCrashHandler64.exe"],
            "Helldivers 2": ["start_protected_game.exe"],
        },
    )
    _write_manifest(tmp_path, "990080", "Hogwarts Legacy", "Hogwarts Legacy")
    _write_manifest(tmp_path, "553850", "HELLDIVERS™ 2", "Helldivers 2")

    games = {g.id: g for g in _service(tmp_path, roots=[str(tmp_path)]).detect()}

    hogwarts = games["steam:990080"]
    assert hogwarts.installed is True
    assert hogwarts.name == "Hogwarts Legacy"
    assert hogwarts.source == "Steam"
    assert hogwarts.appid == "990080"
    assert hogwarts.location.endswith("HogwartsLegacy.exe")

    helldivers = games["steam:553850"]
    assert helldivers.installed is True
    assert helldivers.name == "HELLDIVERS™ 2"


def test_detect_skips_tool_manifests(tmp_path) -> None:
    _make_steam(tmp_path, {"Steamworks Shared": []})
    _write_manifest(tmp_path, "228980", "Steamworks Common Redistributables", "Steamworks Shared")

    ids = {g.id for g in _service(tmp_path, roots=[str(tmp_path)]).detect()}
    assert "steam:228980" not in ids


def test_detect_manifest_supersedes_known_folder_name(tmp_path) -> None:
    # Dota 2 installs into "dota 2 beta", so a manifest lookup by appid must win
    # over the curated steam_folder name and must not create a duplicate entry.
    _make_steam(tmp_path, {"dota 2 beta": ["dota2.exe"]})
    _write_manifest(tmp_path, "570", "Dota 2", "dota 2 beta")

    games = {g.id: g for g in _service(tmp_path, roots=[str(tmp_path)]).detect()}
    assert games["dota2"].installed is True
    assert games["dota2"].location.endswith("dota2.exe")
    assert "steam:570" not in games


def test_detect_ignores_manifest_without_folder(tmp_path) -> None:
    _write_manifest(tmp_path, "3764200", "Resident Evil Requiem", "Missing Folder")
    ids = {g.id for g in _service(tmp_path, roots=[str(tmp_path)]).detect()}
    assert "steam:3764200" not in ids


def test_detect_ignores_broken_manifest(tmp_path) -> None:
    steamapps = tmp_path / "steamapps"
    steamapps.mkdir(parents=True)
    (steamapps / "appmanifest_bad.acf").write_text('"name" "Broken', encoding="utf-8")
    (steamapps / "common" / "Whatever").mkdir(parents=True)
    # Missing appid/installdir -> skipped, no crash.
    games = _service(tmp_path, roots=[str(tmp_path)]).detect()
    assert all(not g.id.startswith("steam:") for g in games)


def test_is_game_running_scans_generic_steam_game(tmp_path) -> None:
    _make_steam(tmp_path, {"Hogwarts Legacy": ["HogwartsLegacy.exe"]})
    _write_manifest(tmp_path, "990080", "Hogwarts Legacy", "Hogwarts Legacy")
    service = _service(tmp_path, roots=[str(tmp_path)], running=["hogwartslegacy.exe"])
    assert service.is_game_running() is True


def test_is_game_running_detects_known_and_custom(tmp_path) -> None:
    exe = tmp_path / "MyGame.exe"
    exe.write_bytes(b"MZ")
    service = _service(tmp_path, running=["chrome.exe"])
    assert service.is_game_running() is False
    service.add_custom("My Game", str(exe))
    service._running_names = lambda: ["chrome.exe", "mygame.exe"]
    assert service.is_game_running() is True
    service._running_names = lambda: ["tslgame.exe"]
    assert service.is_game_running() is True


def test_is_game_running_uses_cache(tmp_path) -> None:
    running = ["cs2.exe"]
    service = _service(tmp_path, running=running, running_cache_s=60.0)
    assert service.is_game_running() is True
    running.clear()
    assert service.is_game_running() is True
    fresh = _service(tmp_path, running=running)
    assert fresh.is_game_running() is False


def test_is_game_running_survives_corrupt_custom_store(tmp_path) -> None:
    (tmp_path / "custom.json").write_text("{bad json", encoding="utf-8")
    service = _service(tmp_path, running=["dota2.exe"])
    assert service.is_game_running() is True
    assert list(tmp_path.glob("custom.json.corrupt-*"))


def test_find_exe_nested(tmp_path) -> None:
    nested = tmp_path / "bin" / "win64"
    nested.mkdir(parents=True)
    exe = nested / "TslGame.exe"
    exe.write_bytes(b"MZ")
    assert _find_exe(tmp_path, ["tslgame.exe"]) == str(exe)
    assert _find_exe(tmp_path, ["missing.exe"]) is None


def test_default_steam_roots_returns_list() -> None:
    roots = default_steam_roots()
    assert isinstance(roots, list)
    assert len(roots) == len(set(r.lower() for r in roots))


def test_default_steam_roots_decodes_vdf_paths(tmp_path, monkeypatch) -> None:
    # VDF escapes only backslashes/quotes; non-ASCII library paths must survive
    # intact (a unicode_escape round-trip would mangle "Ігри").
    import os
    import winreg

    steam_root = tmp_path / "Steam"
    (steam_root / "steamapps").mkdir(parents=True)
    (steam_root / "steamapps" / "libraryfolders.vdf").write_text(
        '"libraryfolders"\n'
        "{\n"
        '    "0"\n    {\n        "path"        "D:\\\\Games\\\\Steam"\n    }\n'
        '    "1"\n    {\n        "path"        "D:\\\\Ігри\\\\Steam"\n    }\n'
        "}\n",
        encoding="utf-8",
    )

    class _Key:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    monkeypatch.setattr(winreg, "OpenKey", lambda *a, **k: _Key())
    monkeypatch.setattr(winreg, "QueryValueEx", lambda key, name: (str(steam_root), 1))
    monkeypatch.setattr(os.path, "isdir", lambda path: False)

    roots = default_steam_roots()
    assert str(steam_root) in roots
    assert "D:\\Games\\Steam" in roots
    assert "D:\\Ігри\\Steam" in roots


# ---------- custom games ----------


def test_add_and_remove_custom(tmp_path) -> None:
    exe = tmp_path / "game.exe"
    exe.write_bytes(b"MZ")
    service = _service(tmp_path)

    game = service.add_custom("My Indie Game", str(exe))
    assert game.custom is True
    assert game.installed is True

    again = {g.id: g for g in service.detect()}
    assert game.id in again

    with pytest.raises(GamingError):
        service.add_custom("My Indie Game", str(exe))

    service.remove_custom(game.id)
    assert game.id not in {g.id for g in service.detect()}


def test_add_custom_requires_existing_file(tmp_path) -> None:
    service = _service(tmp_path)
    with pytest.raises(GamingError):
        service.add_custom("Ghost", str(tmp_path / "missing.exe"))


def test_add_custom_requires_name(tmp_path) -> None:
    exe = tmp_path / "g.exe"
    exe.write_bytes(b"MZ")
    service = _service(tmp_path)
    with pytest.raises(GamingError):
        service.add_custom("   ", str(exe))


def test_remove_unknown_custom_raises(tmp_path) -> None:
    service = _service(tmp_path)
    with pytest.raises(GamingError):
        service.remove_custom("custom:ghost")


def test_remove_builtin_entry_raises(tmp_path) -> None:
    service = _service(tmp_path)
    with pytest.raises(GamingError):
        service.remove_custom("pubg")


def test_custom_persists_between_instances(tmp_path) -> None:
    exe = tmp_path / "g.exe"
    exe.write_bytes(b"MZ")
    _service(tmp_path).add_custom("Persist", str(exe))
    games = _service(tmp_path).detect()
    assert any(g.name == "Persist" for g in games)


# ---------- launch ----------


def test_launch_runs_popen(tmp_path) -> None:
    exe = tmp_path / "game.exe"
    exe.write_bytes(b"MZ")
    calls: list[dict] = []

    class FakeProc:
        pid = 4242

    def fake_popen(args, cwd=None):
        calls.append({"args": args, "cwd": cwd})
        return FakeProc()

    service = _service(tmp_path, popen=fake_popen)
    game = service.add_custom("Launchable", str(exe))
    pid = service.launch(game)
    assert pid == 4242
    assert calls[0]["args"] == [str(exe)]
    assert calls[0]["cwd"] == str(tmp_path)


def test_launch_not_installed_raises(tmp_path) -> None:
    service = _service(tmp_path)
    game = DetectedGame(
        id="cs2", name="CS2", source="Steam",
        location="", installed=False, running=False,
    )
    with pytest.raises(GamingError):
        service.launch(game)


# ---------- gaming mode ----------


def test_activate_applies_gaming_profile(tmp_path) -> None:
    fake = FakeOptimizer(tmp_path)
    service = _service(tmp_path, fake_opt=fake)
    report = service.activate()
    assert fake.apply_calls == [("GAMING", True)]
    assert service.active is True
    assert report.applied


def test_activate_without_restore_point(tmp_path) -> None:
    fake = FakeOptimizer(tmp_path)
    service = _service(tmp_path, fake_opt=fake)
    service.activate(with_restore_point=False)
    assert fake.apply_calls == [("GAMING", False)]


def test_partial_activate_marks_mode_uncertain(tmp_path) -> None:
    fake = FakeOptimizer(tmp_path)

    def partial(
        profile: str,
        *,
        with_restore_point: bool = True,
        avoid_elevation: bool = False,
    ) -> ApplyReport:
        return ApplyReport(applied=("power plan → High performance",), errors=("HAGS failed",))

    fake.apply_profile = partial  # type: ignore[method-assign]
    service = _service(tmp_path, fake_opt=fake)

    report = service.activate(with_restore_point=False)

    assert service.active is True
    assert service.state_uncertain is True
    assert report.errors


def test_activate_failure_keeps_mode_off(tmp_path) -> None:
    fake = FakeOptimizer(tmp_path)
    fake.fail_restore = True
    service = _service(tmp_path, fake_opt=fake)
    report = service.activate()
    assert service.active is False
    assert report.errors


def test_mode_state_write_failure_is_surfaced(tmp_path, monkeypatch) -> None:
    service = _service(tmp_path)

    def fail_save(active, profile):
        raise GamingError("disk full")

    monkeypatch.setattr(service, "_save_mode_state", fail_save)
    report = service.activate(with_restore_point=False)
    assert any("mode state" in e for e in report.errors)
    assert any("may be wrong after restart" in e for e in report.errors)
    assert service.active is True
    assert service.state_uncertain is True


def test_deactivate_reverts(tmp_path) -> None:
    fake = FakeOptimizer(tmp_path)
    service = _service(tmp_path, fake_opt=fake)
    service.activate()
    report = service.deactivate()
    assert fake.revert_calls == 1
    assert service.active is False
    assert report.applied


def test_failed_revert_keeps_gaming_mode_active(tmp_path) -> None:
    fake = FakeOptimizer(tmp_path)
    service = _service(tmp_path, fake_opt=fake)
    service.activate()
    fake.fail_revert = True
    report = service.deactivate()
    assert report.errors
    assert service.active is True
    assert service.state_uncertain is True


def test_active_restored_from_backup_after_restart(tmp_path) -> None:
    # A GAMING-profile backup surviving on disk means the mode really is still on.
    fake = FakeOptimizer(tmp_path)
    fake.backup_path.write_text('{"profile": "GAMING"}', encoding="utf-8")
    assert _service(tmp_path, fake_opt=fake).active is True


def test_inactive_after_restart_without_backup(tmp_path) -> None:
    assert _service(tmp_path).active is False


def test_inactive_after_restart_when_backup_is_other_profile(tmp_path) -> None:
    fake = FakeOptimizer(tmp_path)
    fake.backup_path.write_text('{"profile": "BALANCED"}', encoding="utf-8")
    assert _service(tmp_path, fake_opt=fake).active is False


# ---------- UI ----------


def _select_by_name(page: GamingPage, name: str) -> int:
    for row in range(page.table.rowCount()):
        if page.table.item(row, 0).text() == name:
            page.table.selectRow(row)
            return row
    raise AssertionError(f"{name} not in table")


class CannedGamingService(GamingService):
    def __init__(self, tmp_path) -> None:
        super().__init__(
            steam_roots=lambda: [],
            custom_store=tmp_path / "custom.json",
            profile_store=tmp_path / "profiles.json",
            mode_store=tmp_path / "mode.json",
            optimizer=FakeOptimizer(tmp_path),
            running_names=lambda: ["TslGame.exe"],
        )
        self.games = [
            DetectedGame(
                id="pubg", name="PUBG: BATTLEGROUNDS", source="Steam",
                location=str(tmp_path / "TslGame.exe"), installed=True, running=True,
            ),
            DetectedGame(
                id="custom:mine", name="My Game", source="Custom",
                location=str(tmp_path / "mine.exe"), installed=True, running=False, custom=True,
            ),
        ]
        self.mode_calls: list[str] = []

    def detect(self):
        return list(self.games)

    def activate(
        self,
        *,
        with_restore_point: bool = True,
        profile: str = "GAMING",
        auto: bool = False,
        avoid_elevation: bool = False,
    ) -> ApplyReport:
        self.mode_calls.append("activate")
        self._active = True
        return ApplyReport(applied=("x",), errors=())

    def deactivate(self) -> ApplyReport:
        self.mode_calls.append("deactivate")
        self._active = False
        return ApplyReport(applied=("x",), errors=())


def test_gaming_page_loads_games(qapp, tmp_path) -> None:
    service = CannedGamingService(tmp_path)
    page = GamingPage(service=service)
    page.start_refresh()
    assert _wait_until(qapp, lambda: page.table.rowCount() == 2)
    assert "2 installed" in page.status_label.text()
    assert "1 running" in page.status_label.text()

    _select_by_name(page, "PUBG: BATTLEGROUNDS")
    assert page.detail_name.text() == "PUBG: BATTLEGROUNDS"
    assert "Running" in page.detail_rows["status"].text()
    assert page.launch_button.isEnabled()
    assert not page.remove_button.isEnabled()


def test_gaming_page_custom_has_remove(qapp, tmp_path) -> None:
    service = CannedGamingService(tmp_path)
    page = GamingPage(service=service)
    page.start_refresh()
    assert _wait_until(qapp, lambda: page.table.rowCount() == 2)

    _select_by_name(page, "My Game")
    assert page.remove_button.isEnabled()
    assert page.launch_button.isEnabled()


def test_gaming_page_toggle_mode(qapp, tmp_path, monkeypatch) -> None:
    from PySide6.QtWidgets import QMessageBox

    monkeypatch.setattr(
        QMessageBox, "question",
        staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes),
    )
    service = CannedGamingService(tmp_path)
    page = GamingPage(service=service)
    page.start_refresh()
    assert _wait_until(qapp, lambda: page.table.rowCount() == 2)

    page.start_toggle_mode()
    assert _wait_until(qapp, lambda: service.mode_calls == ["activate"])
    assert _wait_until(qapp, lambda: page._task is None)
    assert page.mode_label.text() == "Mode: ON"
    assert page.mode_button.text() == "Disable gaming mode"

    page.start_toggle_mode()
    assert _wait_until(qapp, lambda: service.mode_calls == ["activate", "deactivate"])
    assert _wait_until(qapp, lambda: page._task is None)
    assert page.mode_label.text() == "Mode: OFF"


def test_gaming_page_mode_uncertain_label(qapp, tmp_path) -> None:
    service = CannedGamingService(tmp_path)
    service.state_uncertain = True
    page = GamingPage(service=service)

    page._update_mode_label()

    assert page.mode_label.text() == tr("game_mode_uncertain")


def test_gaming_page_toggle_cancelled(qapp, tmp_path, monkeypatch) -> None:
    from PySide6.QtWidgets import QMessageBox

    monkeypatch.setattr(
        QMessageBox, "question",
        staticmethod(lambda *a, **k: QMessageBox.StandardButton.No),
    )
    service = CannedGamingService(tmp_path)
    page = GamingPage(service=service)
    page.start_refresh()
    assert _wait_until(qapp, lambda: page.table.rowCount() == 2)

    page.start_toggle_mode()
    assert service.mode_calls == []


def test_known_games_include_arc_raiders(tmp_path) -> None:
    _make_steam(tmp_path, {"Arc Raiders": ["PioneerGame.exe"]})
    service = _service(tmp_path, roots=[str(tmp_path)])
    games = {g.id: g for g in service.detect()}
    arc = games["arc_raiders"]
    assert arc.installed is True
    assert arc.appid == "1808500"
    assert arc.location.endswith("PioneerGame.exe")


def test_game_profiles_persist(tmp_path) -> None:
    service = _service(tmp_path)
    assert service.profile_for("pubg") == "GAMING"
    service.set_game_profile("pubg", "PERFORMANCE")
    assert service.profile_for("pubg") == "PERFORMANCE"
    fresh = _service(tmp_path)
    assert fresh.profile_for("pubg") == "PERFORMANCE"
    with pytest.raises(GamingError):
        fresh.set_game_profile("pubg", "NOPE")


def test_activate_uses_selected_profile(tmp_path) -> None:
    optimizer = FakeOptimizer(tmp_path)
    service = _service(tmp_path, fake_opt=optimizer)
    service.activate(profile="PERFORMANCE", with_restore_point=False)
    assert optimizer.apply_calls == [("PERFORMANCE", False)]
    assert service.active_profile == "PERFORMANCE"


def test_auto_mode_flag_persists_and_clears(tmp_path) -> None:
    optimizer = FakeOptimizer(tmp_path)
    service = _service(tmp_path, fake_opt=optimizer)
    report = service.activate(auto=True, with_restore_point=False, avoid_elevation=True)
    assert report.applied
    assert service.auto_active is True
    assert optimizer.avoid_elevation is True
    fresh = _service(tmp_path, fake_opt=optimizer)
    assert fresh.active is True
    assert fresh.auto_active is True
    fresh.deactivate()
    assert fresh.auto_active is False
    assert _service(tmp_path, fake_opt=optimizer).auto_active is False


def test_manual_activation_is_not_marked_auto(tmp_path) -> None:
    service = _service(tmp_path)
    service.activate(with_restore_point=False)
    assert service.auto_active is False


def test_corrupt_profile_store_is_quarantined(tmp_path) -> None:
    (tmp_path / "profiles.json").write_text("{bad json", encoding="utf-8")
    service = _service(tmp_path)
    assert service.profile_for("pubg") == "GAMING"
    assert list(tmp_path.glob("profiles.json.corrupt-*"))
