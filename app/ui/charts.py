from __future__ import annotations

import math
from collections import deque

from PySide6.QtCore import (
    QPointF,
    QRectF,
    Qt,
)
from PySide6.QtGui import (
    QColor,
    QFontMetrics,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from app.i18n import tr

from .theme import (
    ACCENT,
    BORDER,
    BORDER_HI,
    CARD_PADDING,
    CARD_SPACING,
    PANEL,
    PANEL_ALT,
    RADIUS_LG,
    SPACING_MD,
    SPACING_SM,
    T_BODY,
    T_CAPTION,
    TEXT,
    TEXT_DIM,
    card_shadow,
    ls,
)

# Chart series palette. Colours are deliberately distinct and match the
# dashboard ring cards / legend: CPU - blue (C2), GPU - purple (C3),
# RAM - amber (WARN), network download - blue (C2), upload - amber (WARN).
# Each entry is (label key, theme colour token, pen style). ``label_key`` is
# passed through ``tr`` so network rows reuse the existing i18n strings while
# acronyms (CPU/GPU/RAM) fall back to themselves.
CHART_SERIES: dict[str, tuple[str, str, Qt.PenStyle]] = {
    "cpu": ("CPU", "C2", Qt.PenStyle.SolidLine),
    "gpu": ("GPU", "C3", Qt.PenStyle.SolidLine),
    "ram": ("RAM", "WARN", Qt.PenStyle.SolidLine),
    "net_down": ("dash_net_download", "C2", Qt.PenStyle.SolidLine),
    "net_up": ("dash_net_upload", "WARN", Qt.PenStyle.SolidLine),
}

# Series shown in the "All" tab and which series the "Network" tab plots.
ALL_SERIES = ("ram", "gpu", "cpu")
NET_DOWN_KEY = "net_down"
NET_UP_KEY = "net_up"

# Optional time-window selector values (seconds -> i18n key).
CHART_RANGES = (
    (60, "chart_range_60s"),
    (300, "chart_range_5m"),
    (900, "chart_range_15m"),
    (3600, "chart_range_1h"),
)


def chart_series_color(token: str) -> str:
    from . import theme

    return getattr(theme, token, ACCENT)


def _fmt_rate(value: float) -> str:
    from .format import rate

    return rate(value)


_TIME_STEPS = (5, 10, 15, 30, 60, 120, 300, 600, 1800)


def time_step_for(span: float) -> int:
    """Fixed tick step (seconds) so axis labels land on round values."""
    for step in _TIME_STEPS:
        if span / step <= 6:
            return step
    return _TIME_STEPS[-1]


def chart_line_spec(key: str, multi: bool) -> tuple[bool, float]:
    """(draw fill, pen width): lines are uniform; only CPU keeps the fill in
    multi-series mode so the curves do not cover each other with gradients."""
    primary = (not multi) or key == "cpu"
    return primary, 2.5


def decimate_for_width(values: list[float], max_points: int) -> list[tuple[int, float]]:
    """Reduce a long series to a painter-friendly size without losing peaks.

    Every bucket contributes its minimum and maximum, so a short load spike is
    still visible. The original index is kept in each pair to preserve the
    honest time axis when the curve is drawn.
    """
    count = len(values)
    if count <= 2 or max_points < 2 or count <= max_points:
        return list(enumerate(values))
    bucket = max(2, math.ceil(count / max_points))
    picked: dict[int, float] = {0: values[0], count - 1: values[-1]}
    for start in range(0, count, bucket):
        end = min(count, start + bucket)
        low = high = start
        for idx in range(start + 1, end):
            if values[idx] < values[low]:
                low = idx
            if values[idx] > values[high]:
                high = idx
        picked[low] = values[low]
        picked[high] = values[high]
    return sorted(picked.items())


class _ChartCanvas(QWidget):
    def __init__(self, points: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(ls(130))
        self.setMouseTracking(True)
        self.key = "all"
        self._percent = True
        self._hidden: set[str] = set()
        self._history: dict[str, deque[float]] = {}
        self._times: deque[float] = deque(maxlen=points)
        self._points = points
        self._range_seconds = 0
        self._hover_x: float | None = None

    def set_key(self, key: str, percent: bool) -> None:
        self.key = key
        self._percent = percent
        self.update()

    def set_hidden(self, keys: set[str]) -> None:
        self._hidden = set(keys)
        self.update()

    def set_range(self, seconds: int) -> None:
        self._range_seconds = max(0, int(seconds))
        self.update()

    def _visible_indices(self) -> list[int]:
        count = len(self._times)
        if count == 0:
            return []
        if self._range_seconds <= 0:
            return list(range(count))
        cutoff = self._times[-1] - self._range_seconds
        return [i for i, ts in enumerate(self._times) if ts >= cutoff]

    def _series_values(self, key: str, indices: list[int] | None = None) -> list[float]:
        hist = self._history.get(key)
        if not hist:
            return []
        if indices is None:
            indices = self._visible_indices()
        return [hist[i] for i in indices if i < len(hist)]

    def push(self, ts: float, values: dict[str, float | None]) -> None:
        self._times.append(ts)
        for key, value in values.items():
            hist = self._history.setdefault(key, deque(maxlen=self._points))
            if value is None:
                value = hist[-1] if hist else 0.0  # a missed reading must not look like a drop to 0
            hist.append(float(value))
        self.update()

    def clear(self) -> None:
        self._times.clear()
        self._history.clear()
        self._hover_x = None
        self.update()

    @staticmethod
    def _span_text(seconds: float) -> str:
        # One format for every tick (-m:ss) so units never mix on the axis.
        total = max(0, int(round(seconds)))
        return f"-{total // 60}:{total % 60:02d}"

    def _time_ticks(self, span: float, width: float) -> list[tuple[float, str]]:
        """(x, label) pairs aligned to fixed second steps (right edge = now)."""
        if span <= 1 or width <= 0:
            return []
        step = time_step_for(span)
        ticks: list[tuple[float, str]] = []
        k = 1
        while k * step < span * 0.97:
            x = width - (k * step) / span * width
            if x <= width - 70 and (not ticks or ticks[-1][0] - x >= 44) and x >= 34:
                label = (
                    tr("chart_ago_s", n=int(k * step))
                    if span <= 60
                    else self._span_text(k * step)
                )
                ticks.append((x, label))
            k += 1
        return ticks

    def _series_to_draw(self) -> list[tuple[str, QColor, Qt.PenStyle]]:
        """Return ``(history key, colour, pen style)`` for the active tab."""
        if self.key == "all":
            keys = list(ALL_SERIES)
        elif self.key == "net":
            keys = [k for k in (NET_DOWN_KEY, NET_UP_KEY) if self._history.get(k)]
            if not keys and self._history.get("net"):
                keys = ["net"]  # legacy single-line payload
        else:
            keys = [self.key]
        keys = [k for k in keys if k not in self._hidden]
        series: list[tuple[str, QColor, Qt.PenStyle]] = []
        for key in keys:
            _label, token, style = CHART_SERIES.get(key, (key, "ACCENT", Qt.PenStyle.SolidLine))
            series.append((key, QColor(chart_series_color(token)), style))
        return series

    @staticmethod
    def _smooth(values: list[float], window: int = 3) -> list[float]:
        """Centered moving average so sensor noise does not look like spikes."""
        if window < 2 or len(values) < window:
            return list(values)
        half = window // 2
        out: list[float] = []
        for i in range(len(values)):
            lo = max(0, i - half)
            hi = min(len(values), i + half + 1)
            segment = values[lo:hi]
            out.append(sum(segment) / len(segment))
        return out

    def _axis_hi(self, series: list[tuple[str, QColor, Qt.PenStyle]]) -> float:
        if self._percent:
            return 100.0
        peak = 0.0
        for key, _color, _style in series:
            vals = self._series_values(key)
            if vals:
                peak = max(peak, max(vals))
        # Floor keeps tiny idle traffic a flat line instead of a spike.
        return max(peak * 1.25, 100 * 1024.0)

    def _axis_label(self, hi: float, frac: float) -> str:
        if self._percent:
            return f"{hi * frac:.0f}%"
        from .format import rate

        return rate(hi * frac)

    def _plot_metrics(self) -> tuple[float, float]:
        """(left margin, bottom margin) matching what paintEvent reserves."""
        font = self.font()
        font.setPixelSize(T_CAPTION)
        metrics = QFontMetrics(font)
        hi = 100.0 if self._percent else self._axis_hi(self._series_to_draw())
        tick_labels = [self._axis_label(hi, frac) for frac in (1.0, 0.5, 0.0)]
        left = max(metrics.horizontalAdvance(lbl) for lbl in tick_labels) + 12
        return left, 20.0

    def _plot_rect(self) -> QRectF:
        left, bottom = self._plot_metrics()
        return QRectF(left, 6, max(10.0, self.width() - left - 10), self.height() - bottom - 10)

    def mouseMoveEvent(self, event) -> None:
        self._hover_x = event.position().x()
        self.update()

    def leaveEvent(self, event) -> None:
        self._hover_x = None
        self.update()

    def _paint_hover(self, painter: QPainter, plot: QRectF, series: list) -> None:
        """Accent crosshair, per-series dots and a drawn value box under the cursor."""
        from datetime import datetime

        indices = self._visible_indices()
        count = len(indices)
        if self._hover_x is None or count < 2 or not plot.left() <= self._hover_x <= plot.right():
            return
        idx = round((self._hover_x - plot.left()) / plot.width() * (count - 1))
        x = plot.left() + idx / (count - 1) * plot.width()
        cross = QColor(ACCENT)
        cross.setAlpha(170)
        painter.setPen(QPen(cross, 1, Qt.PenStyle.DotLine))
        painter.drawLine(QPointF(x, plot.top()), QPointF(x, plot.bottom()))
        rows: list[tuple[str, QColor]] = []
        visible_times = [self._times[i] for i in indices]
        time_text = (
            datetime.fromtimestamp(visible_times[idx]).strftime("%H:%M:%S")
            if 0 <= idx < len(visible_times)
            else ""
        )
        if time_text:
            rows.append((time_text, QColor(TEXT_DIM)))
        hi = 100.0 if self._percent else self._axis_hi(series)
        for key, color, _style in series:
            vals = self._series_values(key, indices)
            if not vals or idx >= len(vals):
                continue
            label_key = CHART_SERIES.get(key, (key, "ACCENT", Qt.PenStyle.SolidLine))[0]
            value = vals[idx]
            # Dot at the hovered sample.
            ratio = max(0.0, min(1.0, value / hi))
            dot = QPointF(x, plot.bottom() - ratio * plot.height())
            painter.setPen(QPen(QColor(PANEL), 1.5))
            painter.setBrush(color)
            painter.drawEllipse(dot, 3.5, 3.5)
            shown = f"{value:.0f}%" if self._percent else f"{_fmt_rate(value)}/s"
            rows.append((f"{tr(label_key)}: {shown}", color))
        if not rows:
            return
        metrics = painter.fontMetrics()
        width = max(metrics.horizontalAdvance(t) for t, _c in rows) + 16
        height = len(rows) * (metrics.height() + 2) + 8
        bx = x + 10 if x + 10 + width <= plot.right() else x - 10 - width
        box = QRectF(bx, plot.top() + 2, width, height)
        painter.setPen(QPen(QColor(BORDER_HI), 1))
        painter.setBrush(QColor(PANEL))
        painter.drawRoundedRect(box, 6, 6)
        y = box.top() + 4
        for text_, color in rows:
            painter.setPen(color)
            painter.drawText(
                QRectF(box.left() + 8, y, width - 12, metrics.height()),
                Qt.AlignmentFlag.AlignVCenter,
                text_,
            )
            y += metrics.height() + 2

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        series = self._series_to_draw()
        hi = self._axis_hi(series)

        font = painter.font()
        font.setPixelSize(T_CAPTION)
        painter.setFont(font)

        # Reserve room for the widest Y label so nothing is clipped at the edge.
        plot = self._plot_rect()
        left = plot.left()

        grid = QColor(BORDER)
        text = QColor(TEXT_DIM)

        # Horizontal grid + Y labels
        for frac in (0.0, 0.25, 0.5, 0.75, 1.0):
            y = plot.bottom() - frac * plot.height()
            painter.setPen(QPen(grid, 1, Qt.PenStyle.DashLine))
            painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            if frac in (0.0, 0.5, 1.0):
                painter.setPen(text)
                painter.drawText(
                    QRectF(0, y - 8, left - 8, 16),
                    Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                    self._axis_label(hi, frac),
                )

        # Stretch the time axis to what we actually have, so the curve fills the
        # plot honestly right after startup instead of hugging the right edge.
        # Ticks sit on fixed second steps (-10s / -20s ... or -m:ss for long spans).
        indices = self._visible_indices()
        visible_times = [self._times[i] for i in indices]
        span = visible_times[-1] - visible_times[0] if len(visible_times) > 1 else 0.0
        painter.setPen(text)
        for x, label in self._time_ticks(span, plot.width()):
            painter.drawText(
                QRectF(plot.left() + x - 30, plot.bottom() + 4, 60, 14),
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
                label,
            )
        painter.drawText(
            QRectF(plot.right() - 60, plot.bottom() + 4, 60, 14),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            tr("dash_chart_now"),
        )

        multi = len(series) > 1
        for key, color, style in series:
            raw = self._series_values(key, indices)
            if len(raw) < 2:
                continue
            values = self._smooth(raw)
            step = plot.width() / max(1, len(indices) - 1)
            x0 = plot.right() - (len(indices) - 1) * step
            # A 3600-point history would rebuild thousands of cubic segments on
            # every snapshot/hover repaint; cap the path to the visible width.
            points = decimate_for_width(values, max(32, int(plot.width() // 3)))

            path = QPainterPath()
            prev = None
            for i, v in points:
                ratio = max(0.0, min(1.0, v / hi))
                pt = QPointF(x0 + i * step, plot.bottom() - ratio * plot.height())
                if prev is None:
                    path.moveTo(pt)
                else:
                    # Smooth cubic segment through the midpoint -> no jagged spikes.
                    mid = (prev.x() + pt.x()) / 2
                    path.cubicTo(QPointF(mid, prev.y()), QPointF(mid, pt.y()), pt)
                prev = pt
            last_x = x0 + points[-1][0] * step

            # Single-series tabs (and CPU in "All") get a gradient fill and a
            # 2px line; the other series stay thin 1px lines so they do not
            # fight the emphasized curve.
            with_fill, pen_width = chart_line_spec(key, multi)
            if with_fill:
                fill = QPainterPath(path)
                fill.lineTo(QPointF(last_x, plot.bottom()))
                fill.lineTo(QPointF(x0, plot.bottom()))
                fill.closeSubpath()
                fill_color = QColor(color)
                fill_color.setAlpha(22)
                painter.fillPath(fill, fill_color)

            pen = QPen(color, pen_width)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            if style == Qt.PenStyle.DashLine:
                pen.setStyle(Qt.PenStyle.DashLine)
                pen.setDashPattern([5.0, 4.0])
            painter.setPen(pen)
            painter.drawPath(path)

        self._paint_hover(painter, plot, series)


class Sparkline(QWidget):
    def __init__(
        self,
        color: str = ACCENT,
        points: int = 90,
        height: int = 40,
        parent: QWidget | None = None,
        *,
        value_range: tuple[float, float] | None = None,
    ) -> None:
        super().__init__(parent)
        self.setFixedHeight(height)
        self._color = color
        self._range = value_range
        self._values: deque[float] = deque(maxlen=points)

    def add(self, value: float) -> None:
        self._values.append(float(value))
        self.update()

    def reset(self) -> None:
        self._values.clear()
        self.update()

    def paintEvent(self, event) -> None:
        if len(self._values) < 2:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect().adjusted(5, 6, -5, -6)
        if self._range is not None:
            lo, hi = self._range
        else:
            lo = 0.0 if min(self._values) >= 0 else min(self._values)
            hi = max(max(self._values) * 1.15, lo + 1.0)
        if hi - lo < 1e-9:
            hi = lo + 1.0

        grid = QColor(BORDER)
        grid.setAlpha(150)
        painter.setPen(QPen(grid, 1, Qt.PenStyle.DotLine))
        for frac in (0.25, 0.5, 0.75):
            y = rect.bottom() - frac * rect.height()
            painter.drawLine(QPointF(rect.left(), y), QPointF(rect.right(), y))

        width = max(rect.width(), 1)
        step = width / (len(self._values) - 1)

        def point(i: int, value: float) -> QPointF:
            ratio = max(0.0, min(1.0, (value - lo) / (hi - lo)))
            return QPointF(rect.left() + i * step, rect.bottom() - ratio * rect.height())

        path = QPainterPath()
        start = point(0, self._values[0])
        path.moveTo(start)
        for i, value in enumerate(self._values):
            path.lineTo(point(i, value))

        fill = QPainterPath(path)
        fill.lineTo(rect.right(), rect.bottom())
        fill.lineTo(rect.left(), rect.bottom())
        fill.closeSubpath()
        fill_color = QColor(self._color)
        fill_color.setAlpha(32)
        painter.fillPath(fill, fill_color)

        pen = QPen(QColor(self._color), 2.0)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.drawPath(path)
        painter.setBrush(QColor(self._color))
        painter.drawEllipse(point(len(self._values) - 1, self._values[-1]), 3.0, 3.0)


class Bar(QWidget):
    def __init__(self, color: str = ACCENT, height: int = 8, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(height)
        self._color = color
        self._percent = 0.0
        self._marker: float | None = None

    def set_percent(self, percent: float | None) -> None:
        self._percent = 0.0 if percent is None else max(0.0, min(100.0, float(percent)))
        self.update()

    def set_color(self, color: str) -> None:
        self._color = color
        self.update()

    def set_marker(self, marker: float | None) -> None:
        """Vertical threshold tick (e.g. 85 C) drawn over the fill."""
        self._marker = None if marker is None else max(0.0, min(100.0, float(marker)))
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect())
        radius = rect.height() / 2
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(PANEL_ALT))
        painter.drawRoundedRect(rect, radius, radius)
        if self._percent > 0:
            width = max(rect.width() * self._percent / 100.0, radius * 2)
            fill = QRectF(rect.left(), rect.top(), min(width, rect.width()), rect.height())
            painter.setBrush(QColor(self._color))
            painter.drawRoundedRect(fill, radius, radius)
        if self._marker is not None and 0 < self._marker < 100:
            x = rect.left() + rect.width() * self._marker / 100.0
            x = min(max(x, rect.left() + 1), rect.right() - 1)
            tick = QColor(TEXT)
            tick.setAlpha(170)
            painter.setPen(QPen(tick, 2))
            painter.drawLine(QPointF(x, rect.top() + 1), QPointF(x, rect.bottom() - 1))


class PerfChart(QFrame):
    """Tabbed history chart (CPU / RAM / GPU / Network) with axes and multi-series curves."""

    SERIES = (
        ("all", "dash_legend_all", True),
        ("cpu", "CPU", True),
        ("ram", "RAM", True),
        ("gpu", "GPU", True),
        ("net", "dash_legend_net", False),
    )

    def __init__(
        self,
        title: str | None = None,
        points: int = 120,
        parent: QWidget | None = None,
        enable_range: bool = False,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        card_shadow(self)
        self.setStyleSheet(
            f"QFrame#card {{ background: {PANEL}; "
            f"border: 1px solid {BORDER}; border-radius: {RADIUS_LG}px; }} "
            f"QFrame#card:hover {{ border-color: {BORDER_HI}; }}"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(CARD_PADDING, CARD_PADDING, CARD_PADDING, CARD_PADDING)
        layout.setSpacing(CARD_SPACING)

        head = QHBoxLayout()
        label = QLabel(title or tr("dash_chart_title"))
        label.setStyleSheet(f"font-size: {T_BODY}px; font-weight: 700; color: {TEXT};")
        label.setWordWrap(True)
        label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        head.addWidget(label)
        self._title_label = label

        legend = QHBoxLayout()
        legend.setSpacing(SPACING_MD)
        self._legend_layout = legend
        self._legend: dict[str, QPushButton] = {}
        head.addLayout(legend)
        layout.addLayout(head)

        tabs = QHBoxLayout()
        tabs.setSpacing(SPACING_MD)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._buttons: dict[str, QPushButton] = {}
        for key, text_key, _pct in self.SERIES:
            button = QPushButton(tr(text_key))
            button.setProperty("seg", True)
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _=False, k=key: self.select(k))
            self._group.addButton(button)
            tabs.addWidget(button)
            self._buttons[key] = button
        tabs.addStretch(1)
        layout.addLayout(tabs)

        self._range_seconds = 0
        self._range_buttons: dict[int, QPushButton] = {}
        self._expanded = False
        self.expand_button: QPushButton | None = None
        if enable_range:
            range_row = QHBoxLayout()
            range_row.setSpacing(SPACING_SM)
            range_row.addStretch(1)
            self._range_group = QButtonGroup(self)
            self._range_group.setExclusive(True)
            for seconds, key in CHART_RANGES:
                button = QPushButton(tr(key))
                button.setProperty("seg", True)
                button.setProperty("compact", True)
                button.setCheckable(True)
                button.setCursor(Qt.CursorShape.PointingHandCursor)
                button.clicked.connect(lambda _=False, s=seconds: self.set_range(s))
                self._range_group.addButton(button)
                range_row.addWidget(button)
                self._range_buttons[seconds] = button
            self.expand_button = QPushButton(tr("chart_expand"))
            self.expand_button.setProperty("seg", True)
            self.expand_button.setProperty("compact", True)
            self.expand_button.setCheckable(True)
            self.expand_button.setCursor(Qt.CursorShape.PointingHandCursor)
            self.expand_button.toggled.connect(self.set_expanded)
            range_row.addWidget(self.expand_button)
            layout.addLayout(range_row)

        self._canvas = _ChartCanvas(points)
        self._hidden: set[str] = set()
        layout.addWidget(self._canvas, 1)
        if enable_range:
            self.set_range(CHART_RANGES[0][0])
        self.select("all")

    def set_title(self, text: str) -> None:
        self._title_label.setText(text)

    def retranslate(self) -> None:
        """Refresh dynamic labels after a language change."""
        self.set_title(tr("dash_chart_title"))
        for key, button in self._buttons.items():
            text_key = next(t for k, t, _p in self.SERIES if k == key)
            button.setText(tr(text_key))
        for seconds, button in self._range_buttons.items():
            text_key = next(key for value, key in CHART_RANGES if value == seconds)
            button.setText(tr(text_key))
        if self.expand_button is not None:
            self.expand_button.setText(tr("chart_collapse" if self._expanded else "chart_expand"))
        self._rebuild_legend(self._canvas.key)

    def set_range(self, seconds: int) -> None:
        """Limit the plotted window to the selected number of seconds."""
        if seconds != 0 and seconds not in self._range_buttons:
            return
        self._range_seconds = seconds
        button = self._range_buttons.get(seconds)
        if button is not None and not button.isChecked():
            button.setChecked(True)
        self._canvas.set_range(seconds)

    def set_expanded(self, expanded: bool) -> None:
        """Grow the canvas inside the scrollable page for a closer look."""
        if self._expanded == expanded:
            return
        self._expanded = expanded
        self.setProperty("expanded", expanded)
        self.style().unpolish(self)
        self.style().polish(self)
        self._canvas.setMinimumHeight(ls(360) if expanded else ls(130))
        self._canvas.updateGeometry()
        self.updateGeometry()
        if self.expand_button is not None:
            self.expand_button.setText(tr("chart_collapse" if expanded else "chart_expand"))

    @property
    def current(self) -> str:
        return self._canvas.key

    @staticmethod
    def _legend_keys(key: str) -> tuple[str, ...]:
        if key == "all":
            return ("cpu", "gpu", "ram")
        if key == "net":
            return (NET_DOWN_KEY, NET_UP_KEY)
        return (key,)

    def _rebuild_legend(self, key: str) -> None:
        while self._legend_layout.count():
            item = self._legend_layout.takeAt(0)
            if item is None:
                continue
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._legend = {}
        for series_key in self._legend_keys(key):
            label_key, token, _style = CHART_SERIES.get(series_key, (series_key, "ACCENT", Qt.PenStyle.SolidLine))
            color = chart_series_color(token)
            pill_btn = QPushButton(f"● {tr(label_key)}")
            pill_btn.setCheckable(True)
            pill_btn.setChecked(series_key not in self._hidden)
            pill_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            pill_btn.setStyleSheet(
                f"QPushButton {{ background: transparent; border: none; font-size: {T_CAPTION}px; "
                f"font-weight: 600; color: {color if series_key not in self._hidden else TEXT_DIM}; padding: 0px; }}"
                f"QPushButton:hover {{ color: {TEXT}; }}"
            )
            pill_btn.clicked.connect(lambda _=False, k=series_key: self._toggle_series(k))
            self._legend_layout.addWidget(pill_btn)
            self._legend[series_key] = pill_btn

    def _toggle_series(self, key: str) -> None:
        """Legend pills toggle series visibility (never hide the last one)."""
        currently_hidden = key in self._hidden
        if currently_hidden:
            self._hidden.discard(key)
        else:
            visible = [k for k in self._legend if k not in self._hidden and k != key]
            if not visible:
                # Keep at least one series on screen: restore this one instead.
                self._hidden.discard(key)
            else:
                self._hidden.add(key)
        pill_btn = self._legend.get(key)
        if pill_btn is not None:
            on = key not in self._hidden
            pill_btn.setChecked(on)
            label_key, token, _style = CHART_SERIES.get(key, (key, "ACCENT", Qt.PenStyle.SolidLine))
            pill_btn.setStyleSheet(
                f"QPushButton {{ background: transparent; border: none; font-size: {T_CAPTION}px; "
                f"font-weight: 600; color: {chart_series_color(token) if on else TEXT_DIM}; padding: 0px; }}"
                f"QPushButton:hover {{ color: {TEXT}; }}"
            )
        self._canvas.set_hidden(self._hidden)

    def select(self, key: str) -> None:
        percent = {k: pct for k, _t, pct in self.SERIES}.get(key, True)
        if key in self._buttons:
            self._buttons[key].setChecked(True)
        self._rebuild_legend(key)
        self._canvas.set_key(key, percent)

    def push(self, ts: float, **values: float | None) -> None:
        self._canvas.push(ts, values)

    def clear(self) -> None:
        self._canvas.clear()

