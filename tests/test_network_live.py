from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHeaderView

from app.i18n.service import I18nService, tr
from app.network import NetworkMonitor, PingResult, ProbeSample
from app.network.service import NetworkService
from app.ui.network import IFACE_COLUMN_KEYS, NetworkPage, PingChartCanvas


def _wait_until(qapp, cond, timeout: float = 6.0) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        qapp.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    return False


def _reply(rtt: int) -> tuple[int, str]:
    return 0, f"Reply from host: bytes=32 time={rtt}ms TTL=56\n"


class _ProbeBox:
    """Controllable fake ping subprocess; default is instant 12 ms reply."""

    def __init__(self) -> None:
        self.delay = 0.0
        self.fail = False
        self.calls: list[str] = []
        self.active = 0
        self.max_active = 0

    def __call__(self, args: Any, timeout: float) -> tuple[int, str]:
        host = str(args[-1])
        self.active += 1
        self.max_active = max(self.max_active, self.active)
        self.calls.append(host)
        try:
            if self.delay:
                time.sleep(self.delay)
            if self.fail:
                return 1, "Request timed out."
            return _reply(12)
        finally:
            self.active -= 1


class _CountingService(NetworkService):
    def __init__(self) -> None:
        super().__init__(
            run=lambda args, timeout: _reply(9),
            resolver=lambda host: None,
            if_stats=lambda: {"Ethernet": True},
            gateway=lambda: "192.168.0.1",
            reg_get=lambda h, k, n: 0,
            flush=lambda: None,
        )
        self.ping_calls = 0

    def ping(self, host: str = "", count: int = 4) -> PingResult:
        self.ping_calls += 1
        return PingResult(host or "1.1.1.1", [9.0], 9.0, 0.0, 9.0, 9.0, None)


def _build(qapp, tmp_path: Path, box: _ProbeBox | None = None):
    box = box or _ProbeBox()
    clock = {"mono": 1000.0, "wall": 1_700_000_000.0}
    mon = NetworkMonitor(
        run=box,
        gateway=lambda: "192.168.0.1",
        counters=lambda: {"Ethernet": {"bytes_sent": 1000, "bytes_recv": 2000}},
        clock=lambda: clock["mono"],
        wall_clock=lambda: clock["wall"],
        store=tmp_path / "network_history.json",
    )
    service = _CountingService()
    page = NetworkPage(service=service, monitor=mon)
    page.resize(1200, 860)
    return page, mon, box, service, clock


def _teardown(qapp, page: NetworkPage) -> None:
    page.stop_live()
    _wait_until(qapp, lambda: page._live_task is None)
    page.close()
    qapp.processEvents()


def test_default_show_does_no_probes_or_gateway_calls(qapp, tmp_path: Path) -> None:
    page, mon, box, service, _ = _build(qapp, tmp_path)
    try:
        page.show()
        qapp.processEvents()
        assert not page._live_enabled
        assert not page._live_timer.isActive()
        assert box.calls == []
        assert service.ping_calls == 0
        assert mon.cached_gateway() is None
        assert page.iface_table.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        assert page.iface_table.columnCount() == 3
        assert page.iface_table.horizontalHeaderItem(0).text() == tr(IFACE_COLUMN_KEYS[0])
        assert all(
            page.iface_table.horizontalHeader().sectionResizeMode(i) == QHeaderView.ResizeMode.Stretch
            for i in range(3)
        )
    finally:
        _teardown(qapp, page)


def test_start_live_updates_chart_metrics_and_interface_table(qapp, tmp_path: Path) -> None:
    page, mon, box, service, _ = _build(qapp, tmp_path)
    try:
        page.start_live()
        assert page._live_enabled is True
        assert page._live_timer.isActive()
        assert page.live_toggle_btn.text() == tr("net_live_stop")
        assert page.live_preset.isEnabled() is False
        assert _wait_until(
            qapp,
            lambda: len(page.live_chart.samples()) >= 2 and page._live_task is None,
        )
        page._live_timer.stop()
        page._update_live_metrics()

        assert page.live_last_label.text() == "12.0 ms"
        assert page.live_avg_label.text() == "12.0 ms"
        assert page.live_loss_label.text() == "0%"
        assert page.iface_table.rowCount() == 1
        assert page.iface_table.item(0, 0).text() == "Ethernet"
        assert page.live_status_label.text() == tr("net_live_probing", host="1.1.1.1")
        assert service.ping_calls == 0  # manual ping card not triggered by live mode

        # stop_live persists one session and is idempotent
        page.stop_live()
        assert not page._live_timer.isActive()
        assert page.live_toggle_btn.text() == tr("net_live_start")
        assert page.live_preset.isEnabled() is True
        assert len(mon.history()) == 1
        assert page.history_label.text() != tr("net_history_empty")
        page.stop_live()
        assert len(mon.history()) == 1
    finally:
        _teardown(qapp, page)


def test_live_loss_shows_error_and_gaps(qapp, tmp_path: Path) -> None:
    page, mon, box, _, _ = _build(qapp, tmp_path)
    try:
        box.fail = True
        page.start_live()
        assert _wait_until(
            qapp,
            lambda: (
                len(page.live_chart.samples()) >= 1
                and page._live_task is None
                and page.live_status_label.text()
                == tr("net_live_loss_err", msg="Request timed out.")
            ),
        )
        page._live_timer.stop()
        assert page.live_loss_label.text() == "100%"
        assert page.live_last_label.text() == "—"
    finally:
        _teardown(qapp, page)


def test_switching_host_finishes_previous_session_once(qapp, tmp_path: Path) -> None:
    page, mon, box, _, clock = _build(qapp, tmp_path)
    try:
        page.start_live()
        assert _wait_until(
            qapp, lambda: len(mon.samples("1.1.1.1")) >= 2 and page._live_task is None
        )
        page._live_timer.stop()

        clock["wall"] += 5.0
        page.live_host_input.setText("8.8.8.8")
        page._on_live_tick()
        assert _wait_until(
            qapp, lambda: len(mon.samples("8.8.8.8")) >= 1 and page._live_task is None
        )
        assert page._live_target == "8.8.8.8"
        assert len(mon.history()) == 1
        assert mon.history()[0]["host"] == "1.1.1.1"

        page.stop_live()
        assert [h["host"] for h in mon.history()] == ["8.8.8.8", "1.1.1.1"]
    finally:
        _teardown(qapp, page)


def test_close_event_finishes_live_session_and_interrupts_task(qapp, tmp_path: Path) -> None:
    page, mon, box, _, _ = _build(qapp, tmp_path)
    try:
        page.start_live()
        assert _wait_until(
            qapp, lambda: len(page.live_chart.samples()) >= 1 and page._live_task is None
        )
        page._live_timer.stop()
        box.delay = 0.4
        page._on_live_tick()
        assert _wait_until(qapp, lambda: page._live_task is not None, timeout=2.0)

        page.close()
        assert not page._live_enabled
        assert not page._live_timer.isActive()
        assert page._live_started_at is None
        assert len(mon.history()) == 1
        assert mon.history()[0]["host"] == "1.1.1.1"
        assert _wait_until(qapp, lambda: page._live_task is None, timeout=5.0)
    finally:
        _teardown(qapp, page)


def test_hide_show_toggles_timer_only_while_live_enabled(qapp, tmp_path: Path) -> None:
    page, mon, box, _, _ = _build(qapp, tmp_path)
    try:
        page.show()
        assert not page._live_timer.isActive()
        page.start_live()
        assert page._live_timer.isActive()
        page.hide()
        assert not page._live_timer.isActive()
        assert page._live_enabled is True
        page.show()
        assert page._live_timer.isActive()
        page.stop_live()
        page.hide()
        page.show()
        assert not page._live_timer.isActive()
    finally:
        _teardown(qapp, page)


def test_invalid_host_never_starts_timer_and_leaves_ping_status_clean(qapp, tmp_path: Path) -> None:
    page, mon, box, _, _ = _build(qapp, tmp_path)
    try:
        idle_text = page.status_label.text()
        page.live_host_input.setText("-t")
        page.start_live()
        assert not page._live_enabled
        assert not page._live_timer.isActive()
        assert box.calls == []
        assert page.status_label.text() == idle_text
        assert page.live_status_label.text().startswith(tr("net_invalid_host", msg="")[:8])
        assert page.live_status_label.text() != tr("net_live_idle")

        # invalid edit while live stops cleanly
        page.live_host_input.setText("8.8.8.8")
        page.start_live()
        assert page._live_enabled
        assert _wait_until(qapp, lambda: page._live_task is None, timeout=4.0)
        page.live_host_input.setText("bad host")
        page._on_live_tick()
        assert not page._live_enabled
        assert not page._live_timer.isActive()
        assert page.status_label.text() == idle_text
    finally:
        _teardown(qapp, page)


def test_live_is_single_flight_under_slow_probe(qapp, tmp_path: Path) -> None:
    box = _ProbeBox()
    box.delay = 0.25
    page, mon, _, _, _ = _build(qapp, tmp_path, box)
    try:
        page.start_live()
        for _ in range(4):
            page._on_live_tick()
            qapp.processEvents()
        assert page._live_task is not None
        assert _wait_until(qapp, lambda: page._live_task is None, timeout=5.0)
        assert box.max_active == 1
        assert len(box.calls) == 1
    finally:
        _teardown(qapp, page)


def test_presets_gateway_and_live_retranslate(qapp, tmp_path: Path) -> None:
    page, mon, _, _, _ = _build(qapp, tmp_path)
    try:
        google_idx = page.live_preset.findData("google")
        assert google_idx >= 0
        page.live_preset.setCurrentIndex(google_idx)
        assert page.live_host_input.text() == "8.8.8.8"

        # gateway preset becomes available after first live tick warms the cache
        page.start_live()
        assert _wait_until(
            qapp,
            lambda: page.live_preset.findData("gateway") >= 0 and page._live_task is None,
        )
        page.stop_live()
        assert _wait_until(qapp, lambda: page._live_task is None, timeout=3.0)
        gw_idx = page.live_preset.findData("gateway")
        page.live_preset.setCurrentIndex(gw_idx)
        assert page.live_host_input.text() == "192.168.0.1"

        try:
            I18nService.instance().set_language("UA", emit=False)
            page.retranslate()
            assert page._live_title.text() == tr("net_live_title")
            new_google_idx = page.live_preset.findData("google")
            assert new_google_idx >= 0
            assert page.live_preset.itemText(new_google_idx) == tr("net_preset_google")
            assert page.live_toggle_btn.text() == tr("net_live_start")
        finally:
            I18nService.instance().set_language("EN", emit=False)
            page.retranslate()
        assert page._live_title.text() == tr("net_live_title")
    finally:
        _teardown(qapp, page)


def test_clear_history_button_empties_history_label(qapp, tmp_path: Path) -> None:
    page, mon, _, _, _ = _build(qapp, tmp_path)
    try:
        mon.probe_once("1.1.1.1")
        mon.finish_session("1.1.1.1", started_at=0.0)
        page._render_history()
        assert page.history_label.text() != tr("net_history_empty")
        page.history_clear_btn.click()
        qapp.processEvents()
        assert mon.history() == []
        assert page.history_label.text() == tr("net_history_empty")
    finally:
        _teardown(qapp, page)


def test_ping_chart_canvas_renders_empty_gaps_and_values(qapp) -> None:
    canvas = PingChartCanvas()
    canvas.resize(520, 140)
    assert canvas.samples() == []
    first = canvas.grab().toImage()
    assert not first.isNull()

    canvas.set_samples(
        [
            ProbeSample(ts=1.0, host="1.1.1.1", rtt_ms=10.0, jitter_ms=None, ok=True),
            ProbeSample(ts=2.0, host="1.1.1.1", rtt_ms=None, jitter_ms=None, ok=False),
            ProbeSample(ts=3.0, host="1.1.1.1", rtt_ms=18.0, jitter_ms=8.0, ok=True),
        ]
    )
    assert len(canvas.samples()) == 3
    third = canvas.grab().toImage()
    assert not third.isNull()
    assert third != first

    canvas.set_samples([ProbeSample(ts=1.0, host="1.1.1.1", rtt_ms=10.0, jitter_ms=None, ok=True)])
    assert not canvas.grab().toImage().isNull()
