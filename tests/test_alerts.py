from __future__ import annotations

from app.alerts import (
    TemperatureAlertMonitor,
    UsageAlert,
    UsageAlertMonitor,
    max_cpu_thermal,
    max_cpu_usage,
    max_disk_usage,
    max_gpu_thermal,
    max_memory_usage,
    max_thermal,
)
from app.sensors import CpuStat, DiskStat, GpuStat, MemoryStat, Snapshot, ThermalStat


def _snap(thermal=(), gpus=(), ts: float = 0.0) -> Snapshot:
    return Snapshot(
        ts=ts,
        thermal=ThermalStat(source="test", temperatures=tuple(thermal)) if thermal else None,
        gpus=tuple(gpus),
    )


def _usage_snap(
    cpu: float | None = 42.0,
    ram: float | None = 60.0,
    disks: tuple[float, ...] = (50.0,),
) -> Snapshot:
    return Snapshot(
        ts=0.0,
        cpu=(
            CpuStat(percent=cpu, per_core=(cpu,), physical_cores=1, logical_cores=1)
            if cpu is not None
            else None
        ),
        memory=(
            MemoryStat(
                total=100,
                used=int(ram),
                available=100 - int(ram),
                percent=ram,
                swap_total=0,
                swap_used=0,
                swap_percent=0.0,
            )
            if ram is not None
            else None
        ),
        disks=tuple(
            DiskStat(f"{i}:\\", f"{i}:\\", "NTFS", 100, int(p), 100 - int(p), p)
            for i, p in enumerate(disks)
        ),
    )


def test_max_thermal_picks_hottest_zone() -> None:
    snap = _snap(thermal=[("cpu", 55.0), ("zone0", 72.0), ("zone1", 61.0)])
    assert max_thermal(snap) == (72.0, "zone0")


def test_max_thermal_considers_gpu() -> None:
    snap = _snap(
        thermal=[("cpu", 55.0)],
        gpus=[GpuStat(0, "RTX 3050 Ti", 30.0, 1, 2, temperature=83.0)],
    )
    assert max_thermal(snap) == (83.0, "RTX 3050 Ti")


def test_max_thermal_none_without_readings() -> None:
    assert max_thermal(_snap()) is None


def test_max_cpu_thermal_ignores_gpu() -> None:
    snap = _snap(
        thermal=[("cpu", 70.0)],
        gpus=[GpuStat(0, "RTX", 30.0, 1, 2, temperature=99.0)],
    )
    assert max_cpu_thermal(snap) == (70.0, "cpu")


def test_max_gpu_thermal_ignores_cpu_zones() -> None:
    snap = _snap(
        thermal=[("cpu", 99.0)],
        gpus=[GpuStat(0, "RTX", 30.0, 1, 2, temperature=75.0)],
    )
    assert max_gpu_thermal(snap) == (75.0, "RTX")


def test_max_cpu_thermal_ignores_gpu_zones_inside_thermal() -> None:
    # LHM on some desktops exposes only a GPU sensor inside the thermal block.
    snap = _snap(thermal=[("gpu", 96.0)])
    assert max_cpu_thermal(snap) is None


def test_max_cpu_thermal_none_without_zones() -> None:
    snap = _snap(gpus=[GpuStat(0, "RTX", 30.0, 1, 2, temperature=75.0)])
    assert max_cpu_thermal(snap) is None


def test_max_gpu_thermal_none_without_gpus() -> None:
    assert max_gpu_thermal(_snap(thermal=[("cpu", 50.0)])) is None


def test_monitor_uses_custom_reading_selector() -> None:
    monitor = TemperatureAlertMonitor(clock=lambda: 0.0, reading=max_gpu_thermal)
    # CPU is hot but GPU is cool → GPU-only monitor must stay silent.
    snap = _snap(
        thermal=[("cpu", 99.0)],
        gpus=[GpuStat(0, "RTX", 30.0, 1, 2, temperature=50.0)],
    )
    assert monitor.check(snap, 90.0) is None


def test_alert_fires_when_crossing_limit() -> None:
    now = [0.0]
    monitor = TemperatureAlertMonitor(cooldown_s=300.0, clock=lambda: now[0])
    snap = _snap(thermal=[("cpu", 95.0)])
    alert = monitor.check(snap, 90.0)
    assert alert is not None
    assert alert.temperature == 95.0
    assert alert.limit == 90.0


def test_alert_silent_below_limit() -> None:
    monitor = TemperatureAlertMonitor(clock=lambda: 0.0)
    assert monitor.check(_snap(thermal=[("cpu", 70.0)]), 90.0) is None


def test_alert_suppressed_within_cooldown() -> None:
    now = [0.0]
    monitor = TemperatureAlertMonitor(cooldown_s=300.0, clock=lambda: now[0])
    hot = _snap(thermal=[("cpu", 95.0)])
    assert monitor.check(hot, 90.0) is not None
    now[0] = 100.0
    assert monitor.check(hot, 90.0) is None


def test_alert_repeats_after_cooldown() -> None:
    now = [0.0]
    monitor = TemperatureAlertMonitor(cooldown_s=300.0, clock=lambda: now[0])
    hot = _snap(thermal=[("cpu", 95.0)])
    assert monitor.check(hot, 90.0) is not None
    now[0] = 301.0
    assert monitor.check(hot, 90.0) is not None


def test_alert_rearms_after_cooling() -> None:
    now = [0.0]
    monitor = TemperatureAlertMonitor(cooldown_s=300.0, clock=lambda: now[0])
    hot = _snap(thermal=[("cpu", 95.0)])
    cool = _snap(thermal=[("cpu", 60.0)])
    assert monitor.check(hot, 90.0) is not None
    assert monitor.check(cool, 90.0) is None
    now[0] = 10.0
    assert monitor.check(hot, 90.0) is not None


class _StubTray:
    def __init__(self) -> None:
        self.messages: list[tuple[str, str]] = []
        self.tooltip = ""
        self.visible = False

    def show_message(self, title: str, body: str) -> None:
        self.messages.append((title, body))

    def set_tooltip(self, text: str) -> None:
        self.tooltip = text


def test_main_window_alerts_on_hot_snapshot(qapp) -> None:
    from app.sensors import SensorManager
    from app.sensors.mock_backend import MockBackend
    from app.settings import SettingsService
    from app.ui.main_window import MainWindow

    settings = SettingsService(
        data={"temp_alerts_enabled": True, "alerts_quiet_during_games": False}
    )
    window = MainWindow(settings=settings)
    tray = _StubTray()
    window.tray = tray
    snap = SensorManager([MockBackend(temperature_c=99.0)]).snapshot()
    window.handle_snapshot(snap)
    # MockBackend reports both a hot CPU zone and a hot GPU → two independent alerts.
    assert len(tray.messages) == 2
    bodies = " ".join(body for _, body in tray.messages)
    assert "90°c" in bodies.lower()
    assert "87°c" in bodies.lower()
    assert "gpu" in bodies.lower()
    assert all("99" in body for _, body in tray.messages)


def test_main_window_uses_fixed_temp_limits(qapp, monkeypatch) -> None:
    from app.sensors import SensorManager
    from app.sensors.mock_backend import MockBackend
    from app.settings import SettingsService
    from app.ui import main_window as main_window_module
    from app.ui.main_window import MainWindow

    monkeypatch.setattr(main_window_module, "TEMP_CPU_C", 90.0)
    monkeypatch.setattr(main_window_module, "TEMP_GPU_C", 100.0)
    settings = SettingsService(
        data={"temp_alerts_enabled": True, "alerts_quiet_during_games": False}
    )
    window = MainWindow(settings=settings)
    tray = _StubTray()
    window.tray = tray
    snap = SensorManager([MockBackend(temperature_c=99.0)]).snapshot()
    window.handle_snapshot(snap)
    assert len(tray.messages) == 1
    assert "90°c" in tray.messages[0][1].lower()


def test_main_window_respects_disabled_alerts(qapp) -> None:
    from app.sensors import SensorManager
    from app.sensors.mock_backend import MockBackend
    from app.settings import SettingsService
    from app.ui.main_window import MainWindow

    settings = SettingsService(data={"temp_alerts_enabled": False})
    window = MainWindow(settings=settings)
    tray = _StubTray()
    window.tray = tray
    snap = SensorManager([MockBackend(temperature_c=99.0)]).snapshot()
    window.handle_snapshot(snap)
    assert tray.messages == []


def test_usage_selectors_read_cpu_ram_and_fullest_disk() -> None:
    snap = _usage_snap(cpu=95.0, ram=88.0, disks=(60.0, 97.0, 80.0))
    assert max_cpu_usage(snap) == (95.0, "CPU")
    assert max_memory_usage(snap) == (88.0, "RAM")
    assert max_disk_usage(snap) == (97.0, "1:\\")


def test_usage_selectors_tolerate_missing_sensors() -> None:
    snap = _usage_snap(cpu=None, ram=None, disks=())
    assert max_cpu_usage(snap) is None
    assert max_memory_usage(snap) is None
    assert max_disk_usage(snap) is None


def test_usage_monitor_rising_edge_cooldown_and_rearm() -> None:
    now = [0.0]
    monitor = UsageAlertMonitor(
        kind="cpu", reading=max_cpu_usage, cooldown_s=300.0, clock=lambda: now[0]
    )
    hot = _usage_snap(cpu=95.0)
    assert monitor.check(hot, 90.0) == UsageAlert(95.0, "CPU", 90.0, "cpu")
    now[0] = 100.0
    assert monitor.check(hot, 90.0) is None
    assert monitor.check(_usage_snap(cpu=50.0), 90.0) is None
    now[0] = 500.0
    assert monitor.check(hot, 90.0) == UsageAlert(95.0, "CPU", 90.0, "cpu")


def test_main_window_alerts_on_high_cpu_and_ram(qapp) -> None:
    from app.settings import SettingsService
    from app.ui.main_window import MainWindow

    settings = SettingsService(
        data={
            "temp_alerts_enabled": False,
            "usage_alerts_enabled": True,
            "alerts_quiet_during_games": False,
        }
    )
    window = MainWindow(settings=settings)
    tray = _StubTray()
    window.tray = tray
    window.handle_snapshot(_usage_snap(cpu=97.0, ram=95.0))
    assert len(tray.messages) == 2
    bodies = " ".join(body for _, body in tray.messages)
    assert "CPU" in bodies
    assert "RAM" in bodies


def test_main_window_alerts_on_full_disk(qapp, monkeypatch) -> None:
    from app.settings import SettingsService
    from app.ui import main_window as main_window_module
    from app.ui.main_window import MainWindow

    monkeypatch.setattr(main_window_module, "CPU_PERCENT", 99.0)
    monkeypatch.setattr(main_window_module, "RAM_PERCENT", 99.0)
    monkeypatch.setattr(main_window_module, "DISK_PERCENT", 90.0)
    settings = SettingsService(
        data={
            "temp_alerts_enabled": False,
            "usage_alerts_enabled": True,
            "alerts_quiet_during_games": False,
        }
    )
    window = MainWindow(settings=settings)
    tray = _StubTray()
    window.tray = tray
    window.handle_snapshot(_usage_snap(disks=(85.0, 98.0)))
    assert len(tray.messages) == 1
    assert "98%" in tray.messages[0][1]


def test_main_window_respects_disabled_usage_alerts(qapp) -> None:
    from app.settings import SettingsService
    from app.ui.main_window import MainWindow

    settings = SettingsService(data={"usage_alerts_enabled": False})
    window = MainWindow(settings=settings)
    tray = _StubTray()
    window.tray = tray
    window.handle_snapshot(_usage_snap(cpu=99.0, ram=99.0, disks=(99.0,)))
    assert tray.messages == []


class _FakeGaming:
    def __init__(self, running: bool) -> None:
        self.running = running
        self.active = False
        self.auto_active = False
        self.state_uncertain = False
        self.activate_calls: list[dict] = []
        self.deactivate_calls = 0

    def is_game_running(self) -> bool:
        return self.running

    def activate(self, **kwargs):
        from types import SimpleNamespace

        self.activate_calls.append(kwargs)
        self.active = True
        self.auto_active = bool(kwargs.get("auto"))
        return SimpleNamespace(applied=("x",), errors=())

    def deactivate(self):
        from types import SimpleNamespace

        self.deactivate_calls += 1
        self.active = False
        self.auto_active = False
        return SimpleNamespace(applied=(), errors=())


def _hot_all_snap() -> Snapshot:
    return Snapshot(
        ts=0.0,
        cpu=CpuStat(percent=99.0, per_core=(99.0,), physical_cores=1, logical_cores=1),
        memory=MemoryStat(100, 99, 1, 99.0, 0, 0, 0.0),
        disks=(DiskStat("C:", "C:", "NTFS", 100, 99, 1, 99.0),),
        thermal=ThermalStat("test", (("CPU", 99.0),)),
        gpus=(GpuStat(0, "RTX", 99.0, 1, 1, temperature=98.0),),
    )


def _quiet_settings(**overrides) -> object:
    from app.settings import SettingsService

    data = {
        "temp_alerts_enabled": True,
        "usage_alerts_enabled": True,
        "alerts_quiet_during_games": True,
    }
    data.update(overrides)
    return SettingsService(data=data)


def test_main_window_silences_cpu_gpu_alerts_during_game(qapp) -> None:
    from app.ui.main_window import MainWindow

    window = MainWindow(settings=_quiet_settings(), gaming=_FakeGaming(True))
    tray = _StubTray()
    window.tray = tray
    window.handle_snapshot(_hot_all_snap())
    assert len(tray.messages) == 2
    bodies = " ".join(body for _, body in tray.messages)
    assert "RAM" in bodies
    assert "99%" in bodies


def test_main_window_quiet_during_games_can_be_disabled(qapp) -> None:
    from app.ui.main_window import MainWindow

    settings = _quiet_settings(alerts_quiet_during_games=False)
    window = MainWindow(settings=settings, gaming=_FakeGaming(True))
    tray = _StubTray()
    window.tray = tray
    window.handle_snapshot(_hot_all_snap())
    assert len(tray.messages) == 5


def test_main_window_alerts_resume_after_game_without_stale_hot_state(qapp) -> None:
    from app.ui.main_window import MainWindow

    gaming = _FakeGaming(True)
    window = MainWindow(settings=_quiet_settings(), gaming=gaming)
    tray = _StubTray()
    window.tray = tray
    window.handle_snapshot(_hot_all_snap())
    assert len(tray.messages) == 2
    gaming.running = False
    window.handle_snapshot(_hot_all_snap())
    assert len(tray.messages) == 5


def test_game_watcher_is_skipped_when_quiet_mode_is_off(qapp, monkeypatch) -> None:
    from app.ui import main_window as mw

    created: list[object] = []

    class _FakeSignal:
        def connect(self, _slot) -> None:
            return None

    class _FakeWatcher:
        def __init__(self, _gaming, *, interval_s: float = 5.0, parent=None) -> None:
            self.started = False
            self.stopped = False
            self.interval_s = interval_s
            created.append(self)

        presence = _FakeSignal()

        def start(self) -> None:
            self.started = True

        def stop(self, timeout_ms: int = 3000) -> bool:
            self.stopped = True
            return True

    monkeypatch.setattr(mw, "_GamePresenceWatcher", _FakeWatcher)
    window = mw.MainWindow(settings=_quiet_settings(alerts_quiet_during_games=False), gaming=_FakeGaming(True))
    window.start_game_watcher()
    window.apply_quiet_games(True)  # still disabled in settings
    assert created == []
    assert window._game_watcher is None

    window.settings.set("alerts_quiet_during_games", True)
    window.apply_quiet_games(True)
    assert len(created) == 1 and created[0].started  # type: ignore[attr-defined]
    window.apply_quiet_games(False)
    assert created[0].stopped  # type: ignore[attr-defined]
    assert window._game_watcher is None


def test_game_presence_watcher_emits_from_background_thread(qapp) -> None:
    import time

    from app.ui.main_window import _GamePresenceWatcher

    watcher = _GamePresenceWatcher(_FakeGaming(True), interval_s=0.05)
    seen: list[bool] = []
    watcher.presence.connect(seen.append)
    watcher.start()
    end = time.monotonic() + 2.0
    while not seen and time.monotonic() < end:
        qapp.processEvents()
        time.sleep(0.01)
    assert watcher.stop()
    assert seen and seen[-1] is True


def _wait_task(qapp, cond, timeout: float = 8.0) -> bool:
    import time

    end = time.monotonic() + timeout
    while time.monotonic() < end:
        qapp.processEvents()
        if cond():
            return True
        time.sleep(0.01)
    qapp.processEvents()
    return cond()


def test_auto_gaming_activates_and_reverts_with_game(qapp) -> None:
    from app.ui.main_window import MainWindow

    gaming = _FakeGaming(False)
    window = MainWindow(settings=_quiet_settings(auto_gaming_mode=True), gaming=gaming)
    window._set_game_running(True)
    assert _wait_task(qapp, lambda: bool(gaming.activate_calls))
    call = gaming.activate_calls[0]
    assert call == {
        "with_restore_point": False,
        "profile": "GAMING",
        "auto": True,
        "avoid_elevation": True,
    }
    assert _wait_task(qapp, lambda: window._auto_gaming_task is None)
    assert window._auto_gaming_applied is True

    window._set_game_running(False)
    assert _wait_task(qapp, lambda: gaming.deactivate_calls == 1)
    assert _wait_task(qapp, lambda: window._auto_gaming_task is None)
    assert window._auto_gaming_applied is False


def test_auto_gaming_disabled_does_not_touch_mode(qapp) -> None:
    from app.ui.main_window import MainWindow

    gaming = _FakeGaming(True)
    window = MainWindow(settings=_quiet_settings(auto_gaming_mode=False), gaming=gaming)
    window._set_game_running(True)
    qapp.processEvents()
    assert gaming.activate_calls == []


def test_reconcile_auto_gaming_keeps_mode_when_game_still_running(qapp) -> None:
    from app.ui.main_window import MainWindow

    gaming = _FakeGaming(True)
    gaming.active = True
    gaming.auto_active = True
    window = MainWindow(settings=_quiet_settings(auto_gaming_mode=True), gaming=gaming)
    window.reconcile_auto_gaming()
    qapp.processEvents()
    assert window._auto_gaming_applied is True
    assert gaming.deactivate_calls == 0


def test_reconcile_auto_gaming_reverts_when_setting_disabled(qapp) -> None:
    from app.ui.main_window import MainWindow

    gaming = _FakeGaming(True)
    gaming.active = True
    gaming.auto_active = True
    window = MainWindow(settings=_quiet_settings(auto_gaming_mode=False), gaming=gaming)
    window.reconcile_auto_gaming()
    assert _wait_task(qapp, lambda: gaming.deactivate_calls == 1)
    assert window._auto_gaming_applied is False


def test_auto_gaming_reverts_if_game_closed_during_activation(qapp) -> None:
    from types import SimpleNamespace

    from app.ui.main_window import MainWindow

    gaming = _FakeGaming(False)
    gaming.active = True
    gaming.auto_active = True
    window = MainWindow(settings=_quiet_settings(auto_gaming_mode=True), gaming=gaming)
    window._game_running = False
    window._on_auto_gaming_done(SimpleNamespace(errors=()))
    assert _wait_task(qapp, lambda: gaming.deactivate_calls == 1)
    assert _wait_task(qapp, lambda: window._auto_gaming_task is None)


def test_cancelled_background_tasks_release_their_slots(qapp) -> None:
    from app.ui.main_window import MainWindow
    from app.ui.tasks import Task

    window = MainWindow(settings=_quiet_settings(auto_gaming_mode=True), gaming=_FakeGaming(False))
    auto_task = Task(fn=lambda: 1, parent=window)
    update_task = Task(fn=lambda: 1, parent=window)
    auto_task.cancelled.connect(window._on_auto_gaming_cancelled)
    update_task.cancelled.connect(window._on_update_check_cancelled)
    window._auto_gaming_task = auto_task
    window._update_task = update_task
    try:
        auto_task.requestInterruption()
        update_task.requestInterruption()
        auto_task.start()
        update_task.start()
        assert auto_task.wait(2000)
        assert update_task.wait(2000)
        assert _wait_task(
            qapp,
            lambda: window._auto_gaming_task is None and window._update_task is None,
            3.0,
        )
    finally:
        window.close()
