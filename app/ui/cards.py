from __future__ import annotations

import html
import math

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QPointF,
    QPropertyAnimation,
    QRectF,
    QSize,
    Qt,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QIcon,
    QPainter,
    QPen,
    QResizeEvent,
)
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from app.i18n import tr

from .charts import Bar, Sparkline
from .icons import glyph
from .theme import (
    ACCENT,
    BORDER,
    BORDER_HI,
    CARD_PADDING,
    CARD_SPACING,
    DANGER,
    MOTION_AMOUNT,
    MOTION_BASE,
    MOTION_VALUE,
    OK,
    PADDING_XL,
    PANEL,
    PANEL_ALT,
    RADIUS_LG,
    SPACING_LG,
    SPACING_MD,
    SPACING_SM,
    SPACING_XL,
    SPACING_XS,
    T_BODY,
    T_CAPTION,
    T_MICRO,
    T_SMALL,
    TEXT_DIM,
    WARN,
    _mix,
    card_shadow,
    ls,
)


def level_color(percent: float, base: str = ACCENT) -> str:
    if percent >= 90:
        return DANGER
    if percent >= 75:
        return WARN
    return base


class ScoreRing(QWidget):
    """Circular 0-100 gauge; child label sits in the middle."""

    def __init__(self, label: QLabel, size: int = 132, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(size, size)
        self._value: float | None = None
        self._shown = 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(MOTION_AMOUNT)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_anim)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(label)

    def _on_anim(self, value) -> None:
        self._shown = float(value)
        self.update()

    def set_value(self, value: float | None) -> None:
        self._value = None if value is None else max(0.0, min(100.0, float(value)))
        self._anim.stop()
        target = self._value or 0.0
        if self.isVisible() and abs(target - self._shown) > 0.5:
            self._anim.setStartValue(self._shown)
            self._anim.setEndValue(target)
            self._anim.start()
        else:
            self._shown = target
            self.update()

    @staticmethod
    def color_for(value: float) -> str:
        if value >= 80:
            return OK
        if value >= 50:
            return WARN
        return DANGER

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        thickness = 10.0
        rect = QRectF(self.rect()).adjusted(thickness, thickness, -thickness, -thickness)
        track = QPen(QColor(PANEL_ALT), thickness)
        track.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(track)
        painter.drawArc(rect, 0, 360 * 16)
        if self._value and self._shown > 0:
            arc = QPen(QColor(self.color_for(self._value)), thickness)
            arc.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(arc)
            painter.drawArc(rect, 90 * 16, int(-360 * 16 * self._shown / 100.0))


class WrapLabel(QLabel):
    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setWordWrap(True)

    def setText(self, text: str) -> None:
        super().setText(text)
        self.setMinimumHeight(0)
        self._fit_height()
        self.updateGeometry()

    def minimumSizeHint(self) -> QSize:
        hint = super().minimumSizeHint()
        needed = self.heightForWidth(max(1, self.width()))
        if needed > 0:
            hint.setHeight(max(hint.height(), needed))
        return hint

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._fit_height()

    def _fit_height(self) -> None:
        needed = self.heightForWidth(max(1, self.width()))
        if needed > 0 and self.minimumHeight() != needed:
            self.setMinimumHeight(needed)


class CardTitleLabel(QLabel):
    """A ``cardTitle`` label that paints its own short accent bar on the left.

    Kept as a real QLabel so pages can ``setText`` it (retranslate) exactly as
    before — the only new behaviour is the paint-not-QSS accent bar, which
    cannot be done in QSS for a bare QLabel (border-left doesn't render).
    """

    def __init__(self, text: str = "", accent: str = ACCENT, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setObjectName("cardTitle")
        self._accent = accent
        self.setWordWrap(True)
        self.setContentsMargins(0, 0, 0, 0)

    def set_accent(self, accent: str) -> None:
        self._accent = accent
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 (Qt signature)
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        bar_h = min(14, self.height() - 2)
        if bar_h < 4:
            return
        y = (self.height() - bar_h) / 2
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(self._accent))
        painter.drawRoundedRect(QRectF(0.0, y, 3.0, float(bar_h)), 1.5, 1.5)


class CardHeading(QWidget):
    """Card caption row: a short accent bar followed by the title label."""

    def __init__(self, text: str, accent: str = ACCENT) -> None:
        super().__init__()
        self.setObjectName("cardHeading")
        hl = QHBoxLayout(self)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(0)
        self.label = CardTitleLabel(text, accent)
        hl.addWidget(self.label, 1)  # full width: wraps only when the card is truly narrow


def card_heading(text: str, accent: str = ACCENT) -> CardHeading:
    """Card caption: a short accent bar + the uppercase mono title."""
    return CardHeading(text, accent)


def glyph_tile(icon: str, color: str = ACCENT, size: int | None = None) -> QLabel:
    tile = QLabel()
    tile.setObjectName("iconTile")
    tile.setFixedSize(size or ls(38), size or ls(38))
    tile.setAlignment(Qt.AlignmentFlag.AlignCenter)
    tile.setPixmap(
        glyph(icon, color).scaled(ls(22), ls(22), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    )
    return tile


class _Ring(QWidget):
    """Circular gauge with smooth neon glow; text lives in child labels."""

    def __init__(self, color: str, size: int = 120, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(size, size)
        self._color = color
        self._percent = 0.0
        self._shown = 0.0
        self._has_value = False
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(MOTION_VALUE)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._on_anim)

    def _on_anim(self, value) -> None:
        self._shown = float(value)
        self.update()

    def set_percent(self, percent: float | None) -> None:
        self._has_value = percent is not None
        self._percent = 0.0 if percent is None else max(0.0, min(100.0, float(percent)))
        self._anim.stop()
        if self.isVisible() and abs(self._percent - self._shown) > 0.5:
            self._anim.setStartValue(self._shown)
            self._anim.setEndValue(self._percent)
            self._anim.start()
        else:
            self._shown = self._percent
            self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        thickness = 8.5
        rect = QRectF(self.rect()).adjusted(thickness + 2, thickness + 2, -thickness - 2, -thickness - 2)
        
        # Background circular track
        track = QPen(QColor(PANEL_ALT), thickness)
        track.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(track)
        painter.drawArc(rect, 0, 360 * 16)
        
        if not self._has_value or self._shown <= 0:
            self._paint_threshold(painter, rect, thickness)
            return
            
        span = int(-360 * 16 * self._shown / 100.0)
        # The value arc keeps its series colour at any level; red is reserved
        # for the threshold marker (see _paint_threshold).
        color = QColor(self._color)

        # Flat foreground arc (no neon glow).
        arc = QPen(color, thickness)
        arc.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(arc)
        painter.drawArc(rect, 90 * 16, span)

        self._paint_threshold(painter, rect, thickness)

    @staticmethod
    def _paint_threshold(painter: QPainter, rect: QRectF, thickness: float) -> None:
        """Red tick at the 90% mark — the only red on the ring."""
        angle = math.radians(90 - 360 * 0.9)
        ux, uy = math.cos(angle), -math.sin(angle)
        cx, cy = rect.center().x(), rect.center().y()
        r = rect.width() / 2
        half = thickness / 2 + 1
        pen = QPen(QColor(DANGER), 2.0)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.drawLine(
            QPointF(cx + (r - half) * ux, cy + (r - half) * uy),
            QPointF(cx + (r + half) * ux, cy + (r + half) * uy),
        )


class RingCard(QFrame):
    """Vertical card: header with icon/model, glowing ring with percent, bottom stats."""

    clicked = Signal()

    def __init__(self, title: str, color: str = ACCENT, icon_name: str = "cpu", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        self._shadow = card_shadow(self)
        self._shadow_anim = QPropertyAnimation(self._shadow, b"blurRadius", self)
        self._shadow_anim.setDuration(MOTION_BASE)
        self._shadow_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        # Hover is driven by explicit enter/leave events (property "hot"):
        # the CSS :hover state could get stuck after repaints and left a
        # "random" accent border on the card.
        self.setProperty("hot", False)
        self.setStyleSheet(
            f"QFrame#card {{ background: {PANEL}; "
            f"border: 1px solid {BORDER}; border-radius: {RADIUS_LG}px; }} "
            f"QFrame#card[hot=\"true\"] {{ border-color: {ACCENT}; }}"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(CARD_PADDING, CARD_PADDING, CARD_PADDING, CARD_PADDING)
        layout.setSpacing(CARD_SPACING)

        # Header: Icon + Title + Arrow
        header = QHBoxLayout()
        header.setSpacing(SPACING_SM)
        self.header_icon = QLabel()
        self.header_icon.setPixmap(glyph(icon_name, color).scaled(16, 16, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        header.addWidget(self.header_icon)

        self.header_title = QLabel(title)
        self.header_title.setStyleSheet(f"font-size: {T_SMALL}px; font-weight: 700; color: {TEXT_DIM};")
        header.addWidget(self.header_title)
        header.addStretch(1)

        self.header_arrow = QLabel("›")
        self.header_arrow.setStyleSheet(f"font-size: {T_BODY}px; font-weight: 700; color: {TEXT_DIM};")
        header.addWidget(self.header_arrow)
        layout.addLayout(header)

        # Center ring
        self.ring = _Ring(color, size=124)
        ring_layout = QVBoxLayout(self.ring)
        ring_layout.setContentsMargins(0, 0, 0, 0)
        ring_layout.setSpacing(SPACING_XS)
        ring_layout.addStretch(1)

        self.value = QLabel("—")
        self.value.setObjectName("ringValue")
        self.value.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ring_layout.addWidget(self.value)

        self.center_sub = QLabel(tr("dash_ring_load"))
        self.center_sub.setStyleSheet(f"font-size: {T_MICRO}px; font-weight: 500; color: {TEXT_DIM};")
        self.center_sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        ring_layout.addWidget(self.center_sub)
        ring_layout.addStretch(1)

        layout.addWidget(self.ring, 0, Qt.AlignmentFlag.AlignHCenter)

        # Bottom details (two rows / metrics)
        details_box = QHBoxLayout()
        details_box.setSpacing(SPACING_SM)
        
        self.sub = QLabel("")
        self.sub.setObjectName("ringSub")
        self.sub.setStyleSheet(f"font-size: {T_CAPTION}px; color: {TEXT_DIM};")
        self.sub.setAlignment(Qt.AlignmentFlag.AlignLeft)
        details_box.addWidget(self.sub)

        details_box.addStretch(1)

        self.extra = QLabel("")
        self.extra.setObjectName("cardSub")
        self.extra.setStyleSheet(f"font-size: {T_CAPTION}px; font-weight: 600; color: {OK};")
        self.extra.setAlignment(Qt.AlignmentFlag.AlignRight)
        details_box.addWidget(self.extra)
        
        layout.addLayout(details_box)

        self.spark = Sparkline(color, points=120, height=10, value_range=(0, 100), parent=self)
        self.spark.hide()

        for child in self.findChildren(QWidget):
            child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def set_header(self, text: str) -> None:
        self.header_title.setText(text)

    def set_center_sub(self, text: str) -> None:
        self.center_sub.setText(text)

    def update_metric(
        self,
        value: str,
        sub: str = "",
        percent: float | None = None,
        spark: float | None = None,
        extra: str = "",
        extra_color: str = OK,
    ) -> None:
        self.value.setText(value)
        self.sub.setText(sub)
        self.extra.setText(extra)
        self.extra.setStyleSheet(f"font-size: {T_CAPTION}px; font-weight: 600; color: {extra_color};")
        self.extra.setVisible(bool(extra))
        self.ring.set_percent(percent)
        if spark is not None:
            self.spark.add(spark)
        else:
            self.spark.reset()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    def _set_hot(self, hot: bool) -> None:
        if self.property("hot") == hot:
            return
        self.setProperty("hot", hot)
        self.style().unpolish(self)
        self.style().polish(self)
        # Hover glow: the drop shadow swells instead of scaling the card —
        # animating geometry would fight the layout manager.
        self._shadow_anim.stop()
        self._shadow_anim.setStartValue(float(self._shadow.blurRadius()))
        self._shadow_anim.setEndValue(46.0 if hot else 24.0)
        self._shadow_anim.start()
        self.update()

    def enterEvent(self, event) -> None:
        self._set_hot(True)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._set_hot(False)
        super().leaveEvent(event)

    def hideEvent(self, event) -> None:
        # Hiding while hovered (page switch) must not keep the accent border.
        self._set_hot(False)
        super().hideEvent(event)


class _EmptyHint(QLabel):
    """Centered hint shown over a table viewport while the table has no rows."""

    def __init__(self, table, key: str) -> None:
        super().__init__(table.viewport())
        self._table = table
        self._key = key
        self.setWordWrap(True)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setStyleSheet(
            f"color: {TEXT_DIM}; font-size: {T_BODY}px; background: transparent; "
            f"padding: {SPACING_SM}px {PADDING_XL}px;"
        )
        # Subtle HUD glyph above the copy so an empty table still looks designed.
        self.setPixmap(
            glyph("search", _mix(TEXT_DIM, PANEL, 0.35)).scaled(
                ls(30), ls(30), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
            )
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        table.viewport().installEventFilter(self)
        model = table.model()
        for sig in (model.rowsInserted, model.rowsRemoved, model.modelReset, model.layoutChanged):
            sig.connect(self.refresh)
        self.refresh()

    def eventFilter(self, obj, event) -> bool:
        if event.type() in (QEvent.Type.Resize, QEvent.Type.Show):
            self.refresh()
        return False

    def refresh(self, *_args) -> None:
        from app.i18n import tr

        self.setText(tr(self._key))
        self.setGeometry(self._table.viewport().rect())
        row_count = getattr(self._table, "rowCount", None) or self._table.count
        self.setVisible(row_count() == 0)
        if self.isVisible():
            self.raise_()


def align_numeric_headers(table, columns: tuple[int, ...]) -> None:
    """Right-align header captions of numeric columns (call after setHorizontalHeaderLabels)."""
    for col in columns:
        item = table.horizontalHeaderItem(col)
        if item is not None:
            item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)


def attach_empty_hint(table, key: str) -> _EmptyHint:
    """Show translated text `key` over `table` whenever it has no rows.

    Also left-aligns the column headers: cells are left-aligned, so centred
    headers drift away from the data they describe.
    """
    header = getattr(table, "horizontalHeader", None)
    if header is not None:
        header().setDefaultAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        )
    return _EmptyHint(table, key)


class QuickButton(QPushButton):
    def __init__(self, icon: str, text: str, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setProperty("quick", True)
        self.setIcon(QIcon(glyph(icon, ACCENT)))
        self.setIconSize(QSize(18, 18))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(38)


class ArcGauge(QWidget):
    """240-degree gauge drawn as radial ticks, value text in the middle."""

    TICKS = 40

    def __init__(self, caption: str = "Utilization", base: str = ACCENT, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(ls(170), ls(132))
        self._base = base
        self._percent = 0.0
        self._has_value = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, SPACING_SM, 0, SPACING_LG)
        layout.setSpacing(0)
        layout.addStretch(1)
        self.value_label = QLabel("—")
        self.value_label.setObjectName("gaugeValue")
        self.value_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.value_label)
        self.caption_label = QLabel(caption)
        self.caption_label.setObjectName("cardSub")
        self.caption_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.caption_label)
        layout.addStretch(1)

    def set_percent(self, percent: float | None) -> None:
        self._has_value = percent is not None
        self._percent = 0.0 if percent is None else max(0.0, min(100.0, float(percent)))
        self.update()

    def set_caption(self, text: str) -> None:
        self.caption_label.setText(text)

    def paintEvent(self, event) -> None:
        import math

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        cx, cy = self.width() / 2, self.height() / 2 + 2
        outer = min(self.width(), self.height()) / 2 - 4
        inner = outer - 11
        pen_off = QPen(QColor(BORDER_HI), 3.0)
        pen_off.setCapStyle(Qt.PenCapStyle.RoundCap)
        for i in range(self.TICKS):
            frac = i / (self.TICKS - 1)
            angle = math.radians(210 - 240 * frac)
            active = self._has_value and (i + 0.5) / self.TICKS * 100 <= self._percent
            if active:
                color = self._base if frac < 0.6 else WARN if frac < 0.8 else DANGER
                pen = QPen(QColor(color), 3.4)
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                painter.setPen(pen)
            else:
                painter.setPen(pen_off)
            painter.drawLine(
                QPointF(cx + math.cos(angle) * inner, cy - math.sin(angle) * inner),
                QPointF(cx + math.cos(angle) * outer, cy - math.sin(angle) * outer),
            )


class GaugeCard(QFrame):
    more_clicked = Signal()

    def __init__(
        self,
        title: str,
        icon: str,
        caption: str = "Utilization",
        color: str = ACCENT,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        card_shadow(self)
        row = QHBoxLayout(self)
        row.setContentsMargins(CARD_PADDING, CARD_PADDING, SPACING_LG, SPACING_LG)
        row.setSpacing(SPACING_MD)

        left = QVBoxLayout()
        left.setSpacing(CARD_SPACING)
        tile = QLabel()
        tile.setObjectName("iconTile")
        tile.setFixedSize(ls(38), ls(38))
        tile.setAlignment(Qt.AlignmentFlag.AlignCenter)
        tile.setPixmap(glyph(icon, color).scaled(ls(22), ls(22), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        left.addWidget(tile)
        left.addSpacing(SPACING_SM)
        name = QLabel(title)
        name.setObjectName("gaugeTitle")
        left.addWidget(name)
        self.title_label = name
        self.sub = QLabel("")
        self.sub.setObjectName("cardSub")
        self.sub.setWordWrap(True)
        left.addWidget(self.sub)
        left.addStretch(1)
        self.spark = Sparkline(color, points=60, height=26, value_range=(0, 100))
        left.addWidget(self.spark)
        self.more = QPushButton(tr("gauge_view_more"))
        self.more.setObjectName("linkButton")
        self.more.setCursor(Qt.CursorShape.PointingHandCursor)
        self.more.clicked.connect(self.more_clicked)
        left.addWidget(self.more, 0, Qt.AlignmentFlag.AlignLeft)
        row.addLayout(left, 1)

        self.gauge = ArcGauge(caption, color)
        row.addWidget(self.gauge, 0, Qt.AlignmentFlag.AlignVCenter)
        self.value = self.gauge.value_label
        self.bar = self.gauge

    def set_title(self, text: str) -> None:
        self.title_label.setText(text)

    def set_caption(self, text: str) -> None:
        self.gauge.set_caption(text)

    def update_metric(self, value: str, sub: str = "", percent: float | None = None, spark: float | None = None) -> None:
        self.value.setText(value)
        self.sub.setText(sub)
        self.gauge.set_percent(percent)
        if spark is not None:
            self.spark.add(spark)
        else:
            self.spark.reset()


class _VerticalMeter(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(26, 120)
        self._percent = 0.0

    def set_percent(self, percent: float) -> None:
        self._percent = max(0.0, min(100.0, percent))
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0, 0, 0, 0)
        radius = rect.width() / 2
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(PANEL_ALT))
        painter.drawRoundedRect(rect, radius, radius)
        fill_h = max(rect.height() * self._percent / 100.0, rect.width())
        fill = QRectF(rect.left(), rect.bottom() - fill_h, rect.width(), fill_h)
        painter.setBrush(QColor(WARN if self._percent < 60 else DANGER if self._percent >= 85 else OK))
        painter.drawRoundedRect(fill, radius, radius)


class LoadCard(QFrame):
    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        card_shadow(self)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(CARD_PADDING, CARD_PADDING, CARD_PADDING, CARD_PADDING)
        layout.setSpacing(CARD_SPACING)
        title_lbl = QLabel("LOAD")
        title_lbl.setObjectName("cardTitle")
        layout.addWidget(title_lbl)
        self.value = QLabel("—")
        self.value.setObjectName("cardValue")
        layout.addWidget(self.value)
        self.state = QLabel("")
        self.state.setObjectName("cardSub")
        layout.addWidget(self.state)
        self.meter = _VerticalMeter()
        layout.addWidget(self.meter, 1, Qt.AlignmentFlag.AlignHCenter)

    def update_load(self, percent: float | None) -> None:
        if percent is None:
            self.value.setText("—")
            self.state.setText("")
            self.meter.set_percent(0)
            return
        self.value.setText(f"{percent:.0f}%")
        self.state.setText("Light" if percent < 40 else "Normal" if percent < 75 else "Heavy" if percent < 90 else "Critical")
        self.meter.set_percent(percent)


class ActionTile(QPushButton):
    def __init__(self, icon: str, title: str, subtitle: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("tile", True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(64)
        row = QHBoxLayout(self)
        row.setContentsMargins(SPACING_LG, SPACING_MD, SPACING_LG, SPACING_MD)
        row.setSpacing(SPACING_MD)
        tile = QLabel()
        tile.setObjectName("iconTile")
        tile.setFixedSize(ls(38), ls(38))
        tile.setAlignment(Qt.AlignmentFlag.AlignCenter)
        tile.setPixmap(glyph(icon, ACCENT).scaled(ls(22), ls(22), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        row.addWidget(tile)
        texts = QVBoxLayout()
        texts.setSpacing(SPACING_XS)
        head = QLabel(title)
        head.setObjectName("tileTitle")
        texts.addWidget(head)
        sub = QLabel(subtitle)
        sub.setObjectName("cardSub")
        texts.addWidget(sub)
        row.addLayout(texts, 1)
        arrow = QLabel("›")
        arrow.setObjectName("tileArrow")
        row.addWidget(arrow)
        for child in (tile, head, sub, arrow):
            child.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)


class MetricCard(QFrame):
    def __init__(
        self,
        title: str,
        parent: QWidget | None = None,
        *,
        sparkline: bool = True,
        bar: bool = True,
        color: str = ACCENT,
        spark_range: tuple[float, float] | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        card_shadow(self)
        self._color = color

        layout = QVBoxLayout(self)
        layout.setContentsMargins(CARD_PADDING, CARD_PADDING, CARD_PADDING, CARD_PADDING)
        layout.setSpacing(CARD_SPACING)

        heading = card_heading(title, color)
        layout.addWidget(heading)
        title_label = heading.label
        self.title_label = title_label

        self.value = QLabel("—")
        self.value.setObjectName("cardValue")
        layout.addWidget(self.value)

        self.sub = QLabel("")
        self.sub.setObjectName("cardSub")
        self.sub.setWordWrap(True)
        layout.addWidget(self.sub)

        self.spark = Sparkline(color, value_range=spark_range) if sparkline else None
        if self.spark:
            self.spark.setMinimumHeight(40)
            self.spark.setMaximumHeight(16777215)
            self.spark.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            layout.addSpacing(SPACING_SM)
            layout.addWidget(self.spark, 1)
        else:
            layout.addStretch(1)

        self.bar = Bar(color) if bar else None
        if self.bar:
            layout.addSpacing(SPACING_SM)
            layout.addWidget(self.bar)

    def set_title(self, text: str) -> None:
        self.title_label.setText(text)

    def update_metric(self, value: str, sub: str = "", percent: float | None = None, spark: float | None = None) -> None:
        self.value.setText(value)
        self.sub.setText(sub)
        self.sub.setVisible(bool(sub))
        if self.bar:
            self.bar.set_percent(percent)
            if percent is not None:
                self.bar.set_color(level_color(percent, self._color))
            else:
                self.bar.set_color(PANEL_ALT)
        if self.spark:
            if spark is not None:
                self.spark.add(spark)
            else:
                self.spark.reset()


class CardPanel(QFrame):
    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        card_shadow(self)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(CARD_PADDING, CARD_PADDING, CARD_PADDING, CARD_PADDING)
        self._layout.setSpacing(CARD_SPACING)
        heading = card_heading(title)
        self._layout.addWidget(heading)
        self.title_label = heading.label
        self.body = QVBoxLayout()
        self.body.setSpacing(SPACING_SM)
        self._layout.addLayout(self.body)
        self._layout.addStretch(1)
        self._rows: dict[str, tuple[QLabel, Bar, QLabel]] = {}
        self._marker: float | None = None

    def set_title(self, text: str) -> None:
        self.title_label.setText(text)

    def expand_body(self, index: int = 0) -> None:
        self._layout.setStretch(1, 1)
        self._layout.setStretch(2, 0)
        self.body.setStretch(index, 1)

    def set_rows(self, items: list[tuple[str, float | None, str]], marker: float | None = None) -> None:
        self._marker = marker
        if not hasattr(self, "_empty_label"):
            self._empty_label = QLabel(tr("no_data"))
            self._empty_label.setObjectName("cardSub")
            self.body.addWidget(self._empty_label)
        self._empty_label.setText(tr("no_data"))
        self._empty_label.setVisible(not items)
        wanted = [key for key, _p, _t in items]
        for key in list(self._rows):
            if key not in wanted:
                label, bar, text_w = self._rows.pop(key)
                label.deleteLater()
                bar.deleteLater()
                text_w.deleteLater()
        for key, percent, text in items:
            if key not in self._rows:
                label = QLabel(key)
                label.setObjectName("cardRow")
                label.setMinimumWidth(0)
                bar = Bar(ACCENT)
                text_label = QLabel("")
                text_label.setObjectName("cardSub")
                text_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                self.body.addWidget(label)
                self.body.addWidget(bar)
                self.body.addWidget(text_label)
                self._rows[key] = (label, bar, text_label)
            label, bar, text_label = self._rows[key]
            bar.set_percent(percent)
            bar.set_color(level_color(percent or 0, ACCENT))
            bar.set_marker(marker)
            text_label.setText(text)


class ValueListCard(QFrame):
    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        card_shadow(self)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(CARD_PADDING, CARD_PADDING, CARD_PADDING, CARD_PADDING)
        self._layout.setSpacing(CARD_SPACING)
        heading = card_heading(title)
        self._layout.addWidget(heading)
        self.title_label = heading.label
        self._empty = QLabel("—")
        self._empty.setObjectName("cardSub")
        self._layout.addWidget(self._empty)
        self._layout.addStretch(1)
        self._rows: dict[str, QLabel] = {}

    def set_title(self, text: str) -> None:
        self.title_label.setText(text)

    def set_values(self, items: list[tuple[str, str]]) -> None:
        wanted = [key for key, _ in items]
        for key in list(self._rows):
            if key not in wanted:
                row = self._rows.pop(key)
                self._layout.removeWidget(row)
                row.setParent(None)
                row.deleteLater()
        self._empty.setVisible(not items)
        for key, _text in items:
            if key not in self._rows:
                row = QLabel()
                row.setObjectName("cardRow")
                row.setTextFormat(Qt.TextFormat.RichText)
                self._rows[key] = row
                self._layout.insertWidget(len(self._rows), row)
        # One aligned key column for the whole card (labels left, values on a common edge).
        metrics = self.fontMetrics()
        key_width = max((metrics.horizontalAdvance(key) for key in wanted), default=0) + SPACING_XL
        for key, text in items:
            self._rows[key].setText(
                f'<table cellspacing="0" cellpadding="0"><tr>'
                f'<td width="{key_width}" style="color: {TEXT_DIM};">{html.escape(key)}</td>'
                f"<td>{html.escape(text)}</td></tr></table>"
            )

