from __future__ import annotations

import time
from typing import Any

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.i18n import tr
from app.network import (
    DEFAULT_PING_HOST,
    CheckResult,
    InterfaceRate,
    NetworkError,
    NetworkMonitor,
    NetworkService,
    PingResult,
    ProbeSample,
    validate_host,
)

from . import theme
from .activity import record as log_action
from .components import CardTitleLabel, align_numeric_headers, attach_empty_hint
from .format import rate
from .tasks import Task
from .theme import CARD_PADDING, PAGE_MARGINS, SPACING_MD, SPACING_SM, ls

PING_COLUMN_KEYS = ("net_col_time", "net_col_host", "net_col_avg", "net_col_loss", "net_col_result")
DIAG_COLUMN_KEYS = ("net_col_check", "net_col_status", "net_col_detail")
IFACE_COLUMN_KEYS = ("net_col_iface", "net_col_down", "net_col_up")
_METRIC_CAPTION_KEYS = ("net_metric_last", "net_metric_avg", "net_metric_jitter", "net_metric_loss")

_CHECK_NAMES = {"Proxy": "net_chk_proxy", "Internet": "net_chk_internet", "Gateway": "net_chk_gateway",
                "DNS": "net_chk_dns", "Adapters": "net_chk_adapters"}
_CHECK_DETAIL_RULES = (
    (r"no system proxy", "net_cd_noproxy"),
    (r"(?P<host>\S+) avg (?P<n>\d+(?:\.\d+)?)ms", "net_cd_internet"),
    (r"(?P<host>\S+) resolved in (?P<n>\d+(?:\.\d+)?)ms", "net_cd_dns"),
    (r"(?P<n>\d+) up: (?P<names>.+)", "net_cd_adapters"),
    (r"no active adapters", "net_cd_noadapters"),
    (r"no default gateway found", "net_cd_nogateway"),
)


def _check_name(name: str) -> str:
    key = _CHECK_NAMES.get(name)
    return tr(key) if key else name


def _check_detail(detail: str) -> str:
    import re

    for pattern, key in _CHECK_DETAIL_RULES:
        m = re.fullmatch(pattern, detail)
        if m:
            return tr(key, **m.groupdict())
    return detail


def _fmt_ms(value: Any) -> str:
    return f"{float(value):.1f} ms" if value is not None else "—"


class PingChartCanvas(QWidget):
    """RTT timeline for one target: gaps mark packet loss, never bridged."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._samples: list[ProbeSample] = []
        self.setMinimumHeight(ls(92))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def samples(self) -> list[ProbeSample]:
        return list(self._samples)

    def set_samples(self, samples: list[ProbeSample]) -> None:
        self._samples = list(samples)
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        try:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.fillRect(self.rect(), QColor(theme.PANEL_ALT))
            font = painter.font()
            font.setPixelSize(theme.T_CAPTION)
            painter.setFont(font)

            rect = self.rect().adjusted(8, 8, -8, -8)
            if not self._samples:
                painter.setPen(QColor(theme.TEXT_DIM))
                painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, tr("net_live_idle"))
                return

            rtts = [float(s.rtt_ms) for s in self._samples if s.rtt_ms is not None]
            hi = max(rtts + [20.0]) * 1.2
            left = rect.left() + 34.0
            right = rect.right() - 6.0
            top = rect.top() + 4.0
            bottom = rect.bottom() - 4.0
            width = max(1.0, right - left)
            height = max(1.0, bottom - top)

            grid_pen = QPen(QColor(theme.BORDER), 1)
            for i in range(4):
                y = bottom - height * i / 3.0
                painter.setPen(grid_pen)
                painter.drawLine(QPointF(left, y), QPointF(right, y))
                painter.setPen(QColor(theme.TEXT_DIM))
                label_rect = QRectF(rect.left(), y - 8.0, left - rect.left() - 4.0, 16.0)
                painter.drawText(
                    label_rect,
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                    f"{hi * i / 3.0:.0f}",
                )

            n = len(self._samples)
            denom = max(1, n - 1)
            points: list[tuple[float, float] | None] = []
            loss_pen = QPen(QColor(theme.DANGER), 2)
            for i, sample in enumerate(self._samples):
                x = left + width * i / denom
                if sample.rtt_ms is None:
                    points.append(None)
                    painter.setPen(loss_pen)
                    painter.drawLine(QPointF(x, bottom - 9.0), QPointF(x, bottom))
                else:
                    y = bottom - height * min(1.0, float(sample.rtt_ms) / hi)
                    points.append((x, y))

            line_pen = QPen(QColor(theme.C2), 2)
            line_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            dot_pen = QPen(QColor(theme.C2), 1)
            dot_brush = QColor(theme.C2)
            for i, pt in enumerate(points):
                prev = points[i - 1] if i > 0 else None
                if pt is not None and prev is not None:
                    painter.setPen(line_pen)
                    painter.drawLine(QPointF(prev[0], prev[1]), QPointF(pt[0], pt[1]))
                if pt is not None:
                    painter.setPen(dot_pen)
                    painter.setBrush(dot_brush)
                    painter.drawEllipse(QRectF(pt[0] - 2.5, pt[1] - 2.5, 5.0, 5.0))
        finally:
            painter.end()


class NetworkPage(QWidget):
    def __init__(
        self,
        service: NetworkService | None = None,
        parent: QWidget | None = None,
        *,
        monitor: NetworkMonitor | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("page")
        self._service = service or NetworkService()
        self._monitor = monitor or NetworkMonitor()
        self._task: Task | None = None
        self._results: list[PingResult] = []

        self._live_enabled = False
        self._live_task: Task | None = None
        self._live_target = ""
        self._live_started_at: float | None = None
        self._gateway_warmed = False
        self._live_timer = QTimer(self)
        self._live_timer.setInterval(1000)
        self._live_timer.timeout.connect(self._on_live_tick)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(*PAGE_MARGINS)
        layout.setSpacing(SPACING_MD)

        title = QLabel(tr("net_title"))
        title.setObjectName("pageTitle")
        layout.addWidget(title)
        desc = QLabel(tr("net_desc"))
        desc.setObjectName("pageDesc")
        desc.setWordWrap(True)
        layout.addWidget(desc)

        self._title = title
        self._desc = desc

        splitter = QSplitter(Qt.Orientation.Horizontal)

        ping_card = QFrame()
        ping_card.setObjectName("card")
        ping_layout = QVBoxLayout(ping_card)
        ping_layout.setContentsMargins(CARD_PADDING, CARD_PADDING, CARD_PADDING, CARD_PADDING)
        ping_layout.setSpacing(SPACING_SM)

        ping_title = CardTitleLabel(tr("net_ping_title"))
        ping_layout.addWidget(ping_title)
        self._ping_title = ping_title

        controls = QHBoxLayout()
        self.host_input = QLineEdit(DEFAULT_PING_HOST)
        self.host_input.setPlaceholderText(tr("net_host_placeholder"))
        controls.addWidget(self.host_input, 1)
        self.ping_button = QPushButton(tr("net_ping_btn"))
        self.ping_button.setProperty("primary", True)
        self.ping_button.clicked.connect(self.start_ping)
        controls.addWidget(self.ping_button)
        ping_layout.addLayout(controls)

        summary = QHBoxLayout()
        self.avg_label = QLabel(tr("net_avg_none"))
        self.avg_label.setObjectName("statValue")
        self.loss_label = QLabel(tr("net_loss_n", pct=0))
        self.loss_label.setObjectName("statValue")
        summary.addWidget(self.avg_label)
        summary.addWidget(self.loss_label)
        summary.addStretch(1)
        ping_layout.addLayout(summary)

        self.ping_table = QTableWidget(0, len(PING_COLUMN_KEYS))
        attach_empty_hint(self.ping_table, "empty_ping")
        self.ping_table.setHorizontalHeaderLabels([tr(k) for k in PING_COLUMN_KEYS])
        self.ping_table.verticalHeader().setVisible(False)
        self.ping_table.setShowGrid(False)
        self.ping_table.setAlternatingRowColors(True)
        self.ping_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.ping_table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.ping_table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.ping_table.setTextElideMode(Qt.TextElideMode.ElideRight)
        header = self.ping_table.horizontalHeader()
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        for index in range(len(PING_COLUMN_KEYS)):
            header.setSectionResizeMode(index, QHeaderView.ResizeMode.Stretch)
        ping_layout.addWidget(self.ping_table, 1)
        splitter.addWidget(ping_card)

        diag_card = QFrame()
        diag_card.setObjectName("card")
        diag_layout = QVBoxLayout(diag_card)
        diag_layout.setContentsMargins(CARD_PADDING, CARD_PADDING, CARD_PADDING, CARD_PADDING)
        diag_layout.setSpacing(SPACING_SM)

        diag_head = QHBoxLayout()
        diag_title = CardTitleLabel(tr("net_diag_title"))
        diag_head.addWidget(diag_title)
        self._diag_title = diag_title
        diag_head.addStretch(1)
        self.diag_button = QPushButton(tr("net_diag_btn"))
        self.diag_button.setProperty("primary", True)
        self.diag_button.clicked.connect(self.start_diagnostics)
        diag_head.addWidget(self.diag_button)
        self.flush_button = QPushButton(tr("net_flush_btn"))
        self.flush_button.setProperty("secondary", True)
        self.flush_button.clicked.connect(self.start_flush)
        diag_head.addWidget(self.flush_button)
        diag_layout.addLayout(diag_head)

        self.diag_table = QTableWidget(0, len(DIAG_COLUMN_KEYS))
        attach_empty_hint(self.diag_table, "empty_diag")
        self.diag_table.setHorizontalHeaderLabels([tr(k) for k in DIAG_COLUMN_KEYS])
        self.diag_table.verticalHeader().setVisible(False)
        self.diag_table.setShowGrid(False)
        self.diag_table.setAlternatingRowColors(True)
        self.diag_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.diag_table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.diag_table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.diag_table.setTextElideMode(Qt.TextElideMode.ElideRight)
        diag_header = self.diag_table.horizontalHeader()
        diag_header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        diag_header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        diag_header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        diag_header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        diag_layout.addWidget(self.diag_table, 1)

        self.status_label = QLabel(tr("net_idle"))
        self.status_label.setObjectName("cardSub")
        diag_layout.addWidget(self.status_label)
        splitter.addWidget(diag_card)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)

        self._v_splitter = QSplitter(Qt.Orientation.Vertical)
        self._v_splitter.setChildrenCollapsible(False)
        self._v_splitter.setStretchFactor(0, 0)
        self._v_splitter.setStretchFactor(1, 1)
        self._v_splitter.addWidget(self._build_live_card())
        self._v_splitter.addWidget(splitter)
        self._v_splitter.setSizes([ls(360), ls(520)])
        layout.addWidget(self._v_splitter, 1)

        self._preset_signature: tuple[tuple[str, str], ...] = ()
        self._rebuild_presets(select_key="cloudflare")
        self.live_host_input.setText(DEFAULT_PING_HOST)
        self._render_history()

    # ---------- live monitor ----------

    def _build_live_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("card")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(CARD_PADDING, CARD_PADDING, CARD_PADDING, CARD_PADDING)
        card_layout.setSpacing(SPACING_SM)

        head = QHBoxLayout()
        self._live_title = CardTitleLabel(tr("net_live_title"))
        head.addWidget(self._live_title)
        head.addStretch(1)
        self._probe_note = QLabel(tr("net_probe_note"))
        self._probe_note.setObjectName("cardSub")
        head.addWidget(self._probe_note)
        card_layout.addLayout(head)

        controls = QHBoxLayout()
        self.live_preset = QComboBox()
        self.live_preset.currentIndexChanged.connect(self._on_preset_changed)
        controls.addWidget(self.live_preset, 1)
        self.live_host_input = QLineEdit()
        self.live_host_input.setPlaceholderText(tr("net_host_placeholder"))
        self.live_host_input.editingFinished.connect(self._on_live_host_edited)
        controls.addWidget(self.live_host_input, 2)
        self.live_toggle_btn = QPushButton(tr("net_live_start"))
        self.live_toggle_btn.setProperty("primary", True)
        self.live_toggle_btn.clicked.connect(self._toggle_live)
        controls.addWidget(self.live_toggle_btn)
        card_layout.addLayout(controls)

        body = QHBoxLayout()
        body.setSpacing(SPACING_MD)

        left = QVBoxLayout()
        left.setSpacing(SPACING_SM)
        metrics_row = QHBoxLayout()
        metrics_row.setSpacing(SPACING_SM)
        self._metric_captions: list[QLabel] = []
        self.live_last_label = QLabel("—")
        self.live_avg_label = QLabel("—")
        self.live_jitter_label = QLabel("—")
        self.live_loss_label = QLabel("—")
        metric_labels = (
            self.live_last_label,
            self.live_avg_label,
            self.live_jitter_label,
            self.live_loss_label,
        )
        for key, value_label in zip(_METRIC_CAPTION_KEYS, metric_labels, strict=True):
            col = QVBoxLayout()
            col.setSpacing(2)
            caption = QLabel(tr(key))
            caption.setObjectName("cardSub")
            self._metric_captions.append(caption)
            value_label.setObjectName("statValue")
            col.addWidget(caption)
            col.addWidget(value_label)
            metrics_row.addLayout(col, 1)
        left.addLayout(metrics_row)

        self.live_chart = PingChartCanvas()
        left.addWidget(self.live_chart, 1)
        body.addLayout(left, 3)

        right = QVBoxLayout()
        right.setSpacing(SPACING_SM)
        self.iface_table = QTableWidget(0, len(IFACE_COLUMN_KEYS))
        self.iface_table.setHorizontalHeaderLabels([tr(k) for k in IFACE_COLUMN_KEYS])
        self.iface_table.verticalHeader().setVisible(False)
        self.iface_table.setShowGrid(False)
        self.iface_table.setAlternatingRowColors(True)
        self.iface_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.iface_table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.iface_table.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.iface_table.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.iface_table.setMaximumHeight(ls(140))
        iface_header = self.iface_table.horizontalHeader()
        iface_header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        for index in range(len(IFACE_COLUMN_KEYS)):
            iface_header.setSectionResizeMode(index, QHeaderView.ResizeMode.Stretch)
        align_numeric_headers(self.iface_table, (1, 2))
        right.addWidget(self.iface_table)

        history_head = QHBoxLayout()
        self._history_title = QLabel(tr("net_history_title"))
        self._history_title.setObjectName("cardSub")
        history_head.addWidget(self._history_title)
        history_head.addStretch(1)
        self.history_clear_btn = QPushButton(tr("net_history_clear"))
        self.history_clear_btn.setProperty("secondary", True)
        self.history_clear_btn.setProperty("compact", True)
        self.history_clear_btn.clicked.connect(self._clear_history)
        history_head.addWidget(self.history_clear_btn)
        right.addLayout(history_head)

        self.history_label = QLabel(tr("net_history_empty"))
        self.history_label.setObjectName("cardSub")
        self.history_label.setWordWrap(True)
        right.addWidget(self.history_label, 1)
        body.addLayout(right, 2)
        card_layout.addLayout(body, 1)

        self.live_status_label = QLabel(tr("net_live_idle"))
        self.live_status_label.setObjectName("cardSub")
        card_layout.addWidget(self.live_status_label)
        return card

    def _rebuild_presets(self, select_key: str | None = None) -> None:
        presets = self._monitor.presets()
        self._preset_signature = tuple((p.key, p.host) for p in presets)
        key = select_key if select_key is not None else self.live_preset.currentData()
        self.live_preset.blockSignals(True)
        self.live_preset.clear()
        for preset in presets:
            self.live_preset.addItem(tr(preset.label_key), preset.key)
        index = self.live_preset.findData(key) if key else -1
        if index < 0:
            index = self.live_preset.findData("cloudflare")
        if index < 0 and self.live_preset.count():
            index = 0
        self.live_preset.setCurrentIndex(index)
        self.live_preset.blockSignals(False)

    def _on_preset_changed(self, index: int) -> None:
        key = self.live_preset.itemData(index)
        if not key:
            return
        if key == "custom":
            self.live_host_input.setFocus()
            return
        for preset in self._monitor.presets():
            if preset.key == key and preset.host:
                self.live_host_input.setText(preset.host)
                break
        if self._live_enabled:
            self._on_live_tick()

    def _on_live_host_edited(self) -> None:
        if self._live_enabled:
            self._on_live_tick()

    def _toggle_live(self) -> None:
        if self._live_enabled:
            self.stop_live()
        else:
            self.start_live()

    def start_live(self) -> None:
        if self._live_enabled:
            return
        try:
            clean = validate_host(self.live_host_input.text().strip() or DEFAULT_PING_HOST)
        except NetworkError as exc:
            self.live_status_label.setText(tr("net_invalid_host", msg=str(exc)))
            return
        self.live_host_input.setText(clean)
        self._live_target = clean
        self._live_started_at = self._monitor.wall_now()
        self._live_enabled = True
        self._sync_live_button()
        self.live_status_label.setText(tr("net_live_probing", host=clean))
        self.live_chart.set_samples(self._monitor.samples(clean))
        self._update_live_metrics()
        self._live_timer.start()
        self._on_live_tick()

    def stop_live(self) -> None:
        self._live_enabled = False
        self._live_timer.stop()
        self._sync_live_button()
        self.live_status_label.setText(tr("net_live_idle"))
        if self._live_task is None:
            self._finish_live_session()

    def _sync_live_button(self) -> None:
        self.live_toggle_btn.setText(tr("net_live_stop") if self._live_enabled else tr("net_live_start"))
        self.live_preset.setEnabled(not self._live_enabled)

    def _on_live_tick(self) -> None:
        if not self._live_enabled or self._live_task is not None:
            return
        try:
            clean = validate_host(self.live_host_input.text().strip() or DEFAULT_PING_HOST)
        except NetworkError as exc:
            self.stop_live()
            self.live_status_label.setText(tr("net_invalid_host", msg=str(exc)))
            return
        if clean != self._live_target:
            self._finish_live_session()
            self._live_target = clean
            self._live_started_at = self._monitor.wall_now()
            self.live_chart.set_samples(self._monitor.samples(clean))
        target = self._live_target
        need_gateway = not self._gateway_warmed

        def work() -> tuple[ProbeSample | None, list[InterfaceRate]]:
            if need_gateway:
                self._monitor.refresh_gateway()
            sample = self._monitor.probe_once(target) if self._live_enabled else None
            rates = self._monitor.interface_rates()
            return sample, rates

        self._live_task = Task(work, parent=self)
        self._live_task.done.connect(self._after_live)
        self._live_task.failed.connect(self._on_live_failed)
        self._live_task.cancelled.connect(self._on_live_cancelled)
        self._live_task.start()

    def _after_live(self, result: object) -> None:
        self._live_task = None
        self._gateway_warmed = True
        sample: ProbeSample | None = None
        rates: list[InterfaceRate] = []
        if isinstance(result, tuple) and len(result) == 2:
            raw_sample, raw_rates = result
            if isinstance(raw_sample, ProbeSample):
                sample = raw_sample
            if isinstance(raw_rates, list):
                rates = [r for r in raw_rates if isinstance(r, InterfaceRate)]

        signature = tuple((p.key, p.host) for p in self._monitor.presets())
        if signature != self._preset_signature:
            self._rebuild_presets()

        self.iface_table.setRowCount(len(rates))
        for row, r in enumerate(rates):
            self.iface_table.setItem(row, 0, QTableWidgetItem(r.name))
            self.iface_table.setItem(row, 1, QTableWidgetItem(rate(r.down_bps)))
            self.iface_table.setItem(row, 2, QTableWidgetItem(rate(r.up_bps)))

        if sample is not None and sample.host == self._live_target and self._live_enabled:
            self.live_chart.set_samples(self._monitor.samples(self._live_target))
            self._update_live_metrics()
            if sample.ok:
                self.live_status_label.setText(tr("net_live_probing", host=self._live_target))
            else:
                self.live_status_label.setText(
                    tr("net_live_loss_err", msg=sample.error or "no reply")
                )

        if not self._live_enabled:
            self._finish_live_session()
            return
        typed = self.live_host_input.text().strip()
        if typed and typed != self._live_target:
            self._on_live_tick()

    def _on_live_failed(self, message: str) -> None:
        self._live_task = None
        if self._live_enabled:
            self.live_status_label.setText(tr("net_failed", msg=message))
        else:
            self._finish_live_session()

    def _on_live_cancelled(self) -> None:
        self._live_task = None
        if not self._live_enabled:
            self._finish_live_session()

    def _update_live_metrics(self) -> None:
        st = self._monitor.stats(self._live_target) if self._live_target else self._monitor.stats(None)
        self.live_last_label.setText(_fmt_ms(st.last_ms))
        self.live_avg_label.setText(_fmt_ms(st.avg_ms))
        self.live_jitter_label.setText(_fmt_ms(st.jitter_ms))
        self.live_loss_label.setText(f"{st.loss_percent:g}%")

    def _finish_live_session(self) -> None:
        started_at = self._live_started_at
        target = self._live_target
        self._live_started_at = None
        if started_at is not None and target:
            self._monitor.finish_session(target, started_at)
        self._render_history()

    def _clear_history(self) -> None:
        self._monitor.clear_history()
        self._render_history()

    def _render_history(self) -> None:
        items = self._monitor.history()[:3]
        if not items:
            self.history_label.setText(tr("net_history_empty"))
            return
        lines = []
        for entry in items:
            stamp = time.strftime("%H:%M:%S", time.localtime(float(entry.get("ts", 0.0))))
            loss = entry.get("loss_percent")
            lines.append(
                tr(
                    "net_hist_line",
                    time=stamp,
                    host=entry.get("host", ""),
                    avg=_fmt_ms(entry.get("avg_ms")),
                    jitter=_fmt_ms(entry.get("jitter_ms")),
                    loss=f"{float(loss):g}" if loss is not None else "—",
                )
            )
        self.history_label.setText("\n".join(lines))

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self._live_enabled and not self._live_timer.isActive():
            self._live_timer.start()
            self._on_live_tick()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self._live_timer.stop()

    def closeEvent(self, event) -> None:
        self.stop_live()
        if self._live_task is not None:
            self._live_task.requestInterruption()
            self._finish_live_session()
        super().closeEvent(event)

    @property
    def service(self) -> NetworkService:
        return self._service

    def retranslate(self) -> None:
        """Refresh static texts after a language change."""
        self._title.setText(tr("net_title"))
        self._desc.setText(tr("net_desc"))
        self._ping_title.setText(tr("net_ping_title"))
        self._diag_title.setText(tr("net_diag_title"))
        self.host_input.setPlaceholderText(tr("net_host_placeholder"))
        self.ping_button.setText(tr("net_ping_btn"))
        self.diag_button.setText(tr("net_diag_btn"))
        self.flush_button.setText(tr("net_flush_btn"))
        self.avg_label.setText(tr("net_avg_none") if not self._results else self.avg_label.text())
        self.ping_table.setHorizontalHeaderLabels([tr(k) for k in PING_COLUMN_KEYS])
        self.diag_table.setHorizontalHeaderLabels([tr(k) for k in DIAG_COLUMN_KEYS])

        self._live_title.setText(tr("net_live_title"))
        self._probe_note.setText(tr("net_probe_note"))
        self.live_host_input.setPlaceholderText(tr("net_host_placeholder"))
        self._rebuild_presets()
        self._sync_live_button()
        for caption, key in zip(self._metric_captions, _METRIC_CAPTION_KEYS, strict=True):
            caption.setText(tr(key))
        self.iface_table.setHorizontalHeaderLabels([tr(k) for k in IFACE_COLUMN_KEYS])
        align_numeric_headers(self.iface_table, (1, 2))
        self._history_title.setText(tr("net_history_title"))
        self.history_clear_btn.setText(tr("net_history_clear"))
        self._render_history()
        if not self._live_enabled:
            self.live_status_label.setText(tr("net_live_idle"))
        else:
            self.live_status_label.setText(tr("net_live_probing", host=self._live_target))
        self.live_chart.update()

    # ---------- ping ----------

    def start_ping(self) -> None:
        if self._task is not None:
            return
        host = self.host_input.text().strip() or DEFAULT_PING_HOST
        self.status_label.setText(tr("net_pinging", host=host))
        self._set_busy(True)
        self._task = Task(lambda: self._service.ping(host, 4), parent=self)
        self._task.done.connect(self._after_ping)
        self._task.failed.connect(self._on_task_failed)
        self._task.start()

    def _after_ping(self, result: object) -> None:
        self._task = None
        self._set_busy(False)
        if not isinstance(result, PingResult):
            self.status_label.setText(tr("net_ping_failed", msg=result))
            return
        self._results.insert(0, result)
        self._render_ping(result)
        self._update_ping_summary(result)
        if result.error:
            self.status_label.setText(tr("net_ping_err", msg=result.error))
        else:
            self.status_label.setText(tr("net_ping_done", received=result.received, total=result.sent))

    def _render_ping(self, result: PingResult) -> None:
        self.ping_table.setSortingEnabled(False)
        row = self.ping_table.rowCount()
        self.ping_table.insertRow(row)
        self.ping_table.setItem(row, 0, QTableWidgetItem(time.strftime("%H:%M:%S")))
        self.ping_table.setItem(row, 1, QTableWidgetItem(result.host))
        avg = f"{result.avg_ms}ms" if result.avg_ms is not None else "—"
        self.ping_table.setItem(row, 2, QTableWidgetItem(avg))
        self.ping_table.setItem(row, 3, QTableWidgetItem(f"{result.loss_percent:g}%"))
        status = result.error or tr("net_overall_ok")
        self.ping_table.setItem(row, 4, QTableWidgetItem(status))
        self.ping_table.setSortingEnabled(True)

    def _update_ping_summary(self, result: PingResult) -> None:
        if result.avg_ms is not None:
            self.avg_label.setText(f"{tr('net_avg')} {result.avg_ms}ms")
        else:
            self.avg_label.setText(tr("net_avg_none"))
        self.loss_label.setText(tr("net_loss_n", pct=result.loss_percent))

    # ---------- diagnostics ----------

    def start_diagnostics(self) -> None:
        if self._task is not None:
            return
        self.status_label.setText(tr("net_running"))
        self._set_busy(True)
        self._task = Task(self._service.diagnostics, parent=self)
        self._task.done.connect(self._after_diagnostics)
        self._task.failed.connect(self._on_task_failed)
        self._task.start()

    def _after_diagnostics(self, result: object) -> None:
        self._task = None
        self._set_busy(False)
        if not isinstance(result, list):
            self.status_label.setText(tr("net_diag_failed", msg=result))
            return
        checks = [r for r in result if isinstance(r, CheckResult)]
        self.diag_table.setSortingEnabled(False)
        self.diag_table.setRowCount(len(checks))
        for row, check in enumerate(checks):
            name_item = QTableWidgetItem(_check_name(check.name))
            status_item = QTableWidgetItem(tr("net_ok_short") if check.ok else tr("net_fail_short"))
            detail_item = QTableWidgetItem(_check_detail(check.detail))
            detail_item.setToolTip(check.detail)
            self.diag_table.setItem(row, 0, name_item)
            self.diag_table.setItem(row, 1, status_item)
            self.diag_table.setItem(row, 2, detail_item)
        self.diag_table.setSortingEnabled(True)
        failed = sum(1 for c in checks if not c.ok)
        self.status_label.setText(
            tr("net_checks_partial", ok=len(checks) - failed, total=len(checks))
            if failed
            else tr("net_checks_all", total=len(checks))
        )

    def start_flush(self) -> None:
        if self._task is not None:
            return
        self.status_label.setText(tr("net_flushing"))
        self._set_busy(True)
        self._task = Task(self._service.flush_dns, parent=self)
        self._task.done.connect(self._after_flush)
        self._task.failed.connect(self._on_task_failed)
        self._task.start()

    def _after_flush(self, result: object) -> None:
        self._task = None
        self._set_busy(False)
        self.status_label.setText(str(result))
        log_action(tr("act_dns"), tr("act_done"), source="network")

    # ---------- misc ----------

    def _on_task_failed(self, message: str) -> None:
        self._task = None
        self._set_busy(False)
        self.status_label.setText(tr("net_failed", msg=message))

    def _set_busy(self, busy: bool) -> None:
        self.ping_button.setEnabled(not busy)
        self.diag_button.setEnabled(not busy)
        self.flush_button.setEnabled(not busy)
        self.host_input.setEnabled(not busy)
