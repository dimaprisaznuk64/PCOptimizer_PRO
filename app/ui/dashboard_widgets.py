from __future__ import annotations

import getpass
import time

from PySide6.QtCore import QDateTime, Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from app.history import PerformanceHistory, downsample
from app.i18n import tr

from .activity import ActivityLog
from .components import CardTitleLabel, PerfChart
from .icons import glyph
from .theme import (
    ACCENT,
    ACCENT_TINT,
    BORDER,
    BORDER_HI,
    C1,
    C2,
    CARD_PADDING,
    DANGER,
    FONT_MONO,
    OK,
    ON_ACCENT,
    PANEL,
    PANEL_ALT,
    RADIUS_LG,
    RADIUS_MD,
    RADIUS_SM,
    SPACING_LG,
    SPACING_MD,
    SPACING_SM,
    SPACING_XS,
    T_BODY,
    T_CAPTION,
    T_H2,
    T_SMALL,
    T_TITLE,
    TEXT,
    TEXT_DIM,
    WARN,
    card_shadow,
    ls,
)


def _greeting() -> str:
    hour = QDateTime.currentDateTime().time().hour()
    if hour < 5:
        return tr("dash_greet_night")
    if hour < 12:
        return tr("dash_greet_morning")
    if hour < 18:
        return tr("dash_greet_day")
    return tr("dash_greet_evening")


def _user_name() -> str:
    try:
        name = getpass.getuser()
    except Exception:
        name = ""
    return name.replace(".", " ").replace("_", " ").title() or tr("dash_user_fallback")


def _level_color(value: float) -> str:
    if value >= 95:
        return DANGER
    if value >= 85:
        return WARN
    return OK


def _activity_style(level: str) -> tuple[str, str]:
    """(color, glyph) for an activity-log entry level: ok / warn / error.

    Colours are read live from the theme module so a palette switch is honoured.
    """
    from . import theme

    if level == "ok":
        return theme.OK, "check"
    if level == "error":
        return theme.DANGER, "error"
    return theme.WARN, "warning"


class ResourceHistoryWidget(QWidget):
    """Last 60 minutes of recorded CPU/RAM/GPU samples (persistent history)."""

    def __init__(self, history: PerformanceHistory | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.history = history or PerformanceHistory()
        self._last_refresh = 0.0

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(SPACING_XS)
        self.chart = PerfChart(title=tr("dash_hist_title"), points=120)
        layout.addWidget(self.chart, 1)
        self.info = QLabel("")
        self.info.setObjectName("cardSub")
        self.info.setStyleSheet(f"font-size: {T_CAPTION}px; color: {TEXT_DIM};")
        layout.addWidget(self.info)
        self.refresh()

    def refresh(self) -> None:
        self._last_refresh = time.monotonic()
        samples = self.history.query(60.0)
        self.chart.clear()
        if not samples:
            self.info.setText(tr("dash_hist_empty"))
            return
        for sample in downsample(samples, 120):
            self.chart.push(sample.ts, cpu=sample.cpu, ram=sample.ram, gpu=sample.gpu)
        self.info.setText(tr("hist_samples", count=len(samples)))

    def maybe_refresh(self) -> None:
        if time.monotonic() - self._last_refresh >= 30.0:
            self.refresh()

    def retranslate(self) -> None:
        self.chart.retranslate()
        self.chart.set_title(tr("dash_hist_title"))
        self.refresh()


class RecommendationsWidget(QFrame):
    """Actionable hints derived from the current snapshot."""

    action_triggered = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        card_shadow(self)
        self.setStyleSheet(
            f"QFrame#card {{ background: {PANEL}; border: 1px solid {BORDER}; "
            f"border-radius: {RADIUS_LG}px; }} QFrame#card:hover {{ border-color: {BORDER_HI}; }}"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(SPACING_LG, SPACING_MD, SPACING_LG, SPACING_MD)
        layout.setSpacing(SPACING_SM)

        self.title = CardTitleLabel(tr("dash_rec_title"), C1)
        layout.addWidget(self.title)
        self._rows = QVBoxLayout()
        self._rows.setSpacing(SPACING_SM)
        layout.addLayout(self._rows)
        layout.addStretch(1)
        self._specs: list[tuple[str, dict[str, object], str | None]] = []
        self._render()

    def set_items(self, specs: list[tuple[str, dict[str, object], str | None]]) -> None:
        self._specs = list(specs)
        self._render()

    def _render(self) -> None:
        _clear_layout(self._rows)
        if not self._specs:
            hint = QLabel(tr("dash_rec_ok"))
            hint.setWordWrap(True)
            hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
            hint.setStyleSheet(f"font-size: {T_SMALL}px; color: {TEXT_DIM};")
            self._rows.addWidget(hint)
            return
        for key, fmt, target in self._specs:
            row = QHBoxLayout()
            row.setSpacing(SPACING_SM)
            dot = QLabel("●")
            dot.setStyleSheet(f"font-size: {T_CAPTION}px; color: {WARN if target else OK};")
            row.addWidget(dot)
            text = QLabel(tr(key, **fmt))
            text.setWordWrap(True)
            text.setStyleSheet(f"font-size: {T_SMALL}px; color: {TEXT};")
            row.addWidget(text, 1)
            if target:
                button = QPushButton(tr("dash_rec_open"))
                button.setCursor(Qt.CursorShape.PointingHandCursor)
                button.setProperty("secondary", True)
                button.setProperty("compact", True)
                button.style().unpolish(button)
                button.style().polish(button)
                button.clicked.connect(lambda _=False, t=target: self.action_triggered.emit(t))
                row.addWidget(button)
            self._rows.addLayout(row)

    def retranslate(self) -> None:
        self.title.setText(tr("dash_rec_title"))
        self._render()


class HealthWidget(QFrame):
    """PC Health card with cybernetic illustration and full check button."""

    full_check_clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        card_shadow(self)
        self.setStyleSheet(
            f"QFrame#card {{ background: {PANEL}; border: 1px solid {BORDER}; "
            f"border-radius: {RADIUS_LG}px; }} QFrame#card:hover {{ border-color: {BORDER_HI}; }}"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(SPACING_LG, SPACING_MD, SPACING_LG, SPACING_MD)
        layout.setSpacing(SPACING_SM)

        # Graphic box
        graphic = QLabel()
        graphic.setPixmap(glyph("shield", C1).scaled(40, 40, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        graphic.setAlignment(Qt.AlignmentFlag.AlignCenter)
        graphic.setFixedHeight(48)
        layout.addWidget(graphic)

        title = QLabel(tr("dash_health_title"))
        title.setStyleSheet(f"font-size: {T_BODY}px; font-weight: 700; color: {TEXT};")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)
        self.health_title = title

        score_row = QHBoxLayout()
        score_row.setSpacing(SPACING_SM)
        score_row.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.score_label = QLabel("—")
        self.score_label.setStyleSheet(f"font-family: {FONT_MONO}; font-size: {T_TITLE}px; font-weight: 800; color: {OK};")
        score_row.addWidget(self.score_label)

        sub_denom = QLabel("/100")
        sub_denom.setStyleSheet(f"font-size: {T_BODY}px; font-weight: 600; color: {TEXT_DIM};")
        score_row.addWidget(sub_denom)
        layout.addLayout(score_row)

        self.badge = QLabel("")
        self.badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.badge)

        layout.addStretch(1)

        self.button = QPushButton(tr("dash_health_btn"))
        self.button.setProperty("primary", True)
        self.button.setProperty("compact", True)
        self.button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.button.clicked.connect(self.full_check_clicked.emit)
        layout.addWidget(self.button)
        ActivityLog.instance().changed.connect(self._refresh_state)
        self._refresh_state()

    def _refresh_state(self) -> None:
        info = ActivityLog.instance().health
        if info is None:
            self.score_label.setText("—")
            color, text = TEXT_DIM, tr("dash_health_unknown")
        else:
            score, grade = info
            self.score_label.setText(str(score))
            color = OK if score >= 80 else WARN if score >= 60 else DANGER
            from .health import grade_text

            text = f"● {grade_text(grade)}"
        self.score_label.setStyleSheet(f"font-family: {FONT_MONO}; font-size: {T_TITLE}px; font-weight: 800; color: {color};")
        self.badge.setStyleSheet(f"font-size: {T_SMALL}px; font-weight: 600; color: {color};")
        self.badge.setText(text)

    def retranslate(self) -> None:
        self.health_title.setText(tr("dash_health_title"))
        self._refresh_state()
        self.button.setText(tr("dash_health_btn"))


class QuickActionsWidget(QFrame):
    """Quick action vertical buttons list."""

    action_triggered = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        card_shadow(self)
        self.setStyleSheet(
            f"QFrame#card {{ background: {PANEL}; border: 1px solid {BORDER}; "
            f"border-radius: {RADIUS_LG}px; }} QFrame#card:hover {{ border-color: {BORDER_HI}; }}"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(SPACING_LG, SPACING_MD, SPACING_LG, SPACING_MD)
        layout.setSpacing(SPACING_SM)

        title = QLabel(tr("dash_qa_title"))
        title.setStyleSheet(f"font-size: {T_SMALL}px; font-weight: 700; color: {TEXT};")
        layout.addWidget(title)
        self.qa_title = title

        actions = (
            ("cleaner", "dash_qa_clean", "cleaner"),
            ("bolt", "dash_qa_optimize", "optimizer"),
            ("gaming", "dash_qa_gaming", "gaming"),
            ("cleaner", "dash_qa_cache", "cleaner"),
            ("processes", "dash_qa_tasks", "processes"),
        )
        self.buttons: list[QPushButton] = []
        for icon_key, text_key, target in actions:
            btn = QPushButton(f"  {tr(text_key)}")
            btn.setIcon(glyph(icon_key, C1))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.setStyleSheet(
                f"QPushButton {{ background: {PANEL_ALT}; border: 1px solid {BORDER}; "
                f"border-radius: {RADIUS_SM}px; color: {TEXT}; font-size: {T_SMALL}px; font-weight: 600; text-align: left; padding: 6px 10px; }} "
                f"QPushButton:hover {{ background: {ACCENT_TINT}; border-color: {ACCENT}; color: {TEXT}; }}"
            )
            btn.clicked.connect(lambda _=False, t=target: self.action_triggered.emit(t))
            layout.addWidget(btn)
            self.buttons.append(btn)

    def retranslate(self) -> None:
        self.qa_title.setText(tr("dash_qa_title"))
        keys = ("dash_qa_clean", "dash_qa_optimize", "dash_qa_gaming", "dash_qa_cache", "dash_qa_tasks")
        for btn, key in zip(self.buttons, keys, strict=False):
            btn.setText(f"  {tr(key)}")


def _clear_layout(lay) -> None:
    while lay.count():
        item = lay.takeAt(0)
        child = item.layout()
        if child is not None:
            _clear_layout(child)
        elif item.widget() is not None:
            item.widget().deleteLater()


class GamingBannerWidget(QFrame):
    """Banner for Game Mode with glowing accents."""

    configure_clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        card_shadow(self)
        self.setStyleSheet(
            f"QFrame#card {{ background: {PANEL}; "
            f"border: 1px solid {BORDER}; border-radius: {RADIUS_LG}px; }}"
        )
        row = QHBoxLayout(self)
        row.setContentsMargins(CARD_PADDING, CARD_PADDING, CARD_PADDING, CARD_PADDING)
        row.setSpacing(SPACING_LG)

        icon_label = QLabel()
        icon_label.setPixmap(glyph("gaming", C1).scaled(32, 32, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        row.addWidget(icon_label)

        info_box = QVBoxLayout()
        info_box.setSpacing(SPACING_XS)
        h_row = QHBoxLayout()
        h_row.setSpacing(SPACING_SM)
        title = QLabel(tr("dash_gaming_banner"))
        title.setStyleSheet(f"font-size: {T_H2}px; font-weight: 800; color: {TEXT};")
        h_row.addWidget(title)
        self.banner_title = title
        self.status_badge = QLabel("")
        self.status_badge.setStyleSheet(
            f"background: {PANEL_ALT}; color: {OK}; font-size: {T_CAPTION}px; font-weight: 700; "
            f"border: 1px solid {BORDER}; border-radius: {RADIUS_SM}px; padding: 2px 7px;"
        )
        self.status_badge.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        h_row.addWidget(self.status_badge, 0, Qt.AlignmentFlag.AlignVCenter)
        h_row.addStretch(1)
        info_box.addLayout(h_row)

        self.banner_desc = QLabel(tr("dash_gaming_desc"))
        self.banner_desc.setStyleSheet(f"font-size: {T_SMALL}px; color: {TEXT_DIM};")
        info_box.addWidget(self.banner_desc)
        row.addLayout(info_box, 1)

        self.configure_button = QPushButton(tr("dash_gaming_btn"))
        self.configure_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.configure_button.setStyleSheet(
            f"QPushButton {{ background: {ACCENT_TINT}; border: 1px solid {ACCENT}; "
            f"color: {TEXT}; font-size: {T_BODY}px; font-weight: 600; border-radius: {RADIUS_MD}px; padding: 6px 14px; }} "
            f"QPushButton:hover {{ background: {ACCENT}; color: {ON_ACCENT}; }}"
        )
        self.configure_button.clicked.connect(self.configure_clicked.emit)
        row.addWidget(self.configure_button)
        ActivityLog.instance().changed.connect(self._refresh_state)
        self._refresh_state()

    def _refresh_state(self) -> None:
        on = ActivityLog.instance().gaming_active
        self.status_badge.setText(tr("dash_gaming_active") if on else tr("dash_gaming_off"))
        color = OK if on else TEXT_DIM
        border = OK if on else BORDER
        self.status_badge.setStyleSheet(
            f"background: {PANEL_ALT}; color: {color}; font-size: {T_CAPTION}px; font-weight: 700; "
            f"border: 1px solid {border}; border-radius: {RADIUS_SM}px; padding: 2px 7px;"
        )

    def retranslate(self) -> None:
        self.banner_title.setText(tr("dash_gaming_banner"))
        self._refresh_state()
        self.banner_desc.setText(tr("dash_gaming_desc"))
        self.configure_button.setText(tr("dash_gaming_btn"))


class RecentActionsWidget(QFrame):
    """Recent actions log widget with checkmark items."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        card_shadow(self)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)
        self.setMinimumHeight(220)
        self.setStyleSheet(
            f"QFrame#card {{ background: {PANEL}; border: 1px solid {BORDER}; "
            f"border-radius: {RADIUS_LG}px; }} QFrame#card:hover {{ border-color: {BORDER_HI}; }}"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(SPACING_LG, SPACING_MD, SPACING_LG, SPACING_MD)
        layout.setSpacing(SPACING_SM)

        title = QLabel(tr("dash_recent_title"))
        title.setStyleSheet(f"font-size: {T_SMALL}px; font-weight: 700; color: {TEXT};")
        layout.addWidget(title)
        self.recent_title = title

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea { background: transparent; }")
        host = QWidget()
        host.setStyleSheet("background: transparent;")
        self._rows = QVBoxLayout(host)
        self._rows.setContentsMargins(0, 0, 0, 0)
        self._rows.setSpacing(SPACING_SM)
        self._rows.addStretch(1)
        scroll.setWidget(host)
        layout.addWidget(scroll, 1)
        self._scroll = scroll
        self._log = ActivityLog.instance()
        self._log.changed.connect(self._render)
        self._render()

    def _render(self) -> None:
        _clear_layout(self._rows)
        entries = self._log.entries(limit=20)
        if not entries:
            self._rows.addStretch(1)
            empty = QLabel(tr("act_empty"))
            empty.setWordWrap(True)
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setStyleSheet(f"font-size: {T_SMALL}px; color: {TEXT_DIM};")
            self._rows.addWidget(empty)
            self._rows.addStretch(1)
            return
        for e in entries:
            color, icon = _activity_style(e.level)
            r = QHBoxLayout()
            r.setSpacing(SPACING_SM)
            chk = QLabel()
            chk.setPixmap(glyph(icon, color).scaled(14, 14, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
            r.addWidget(chk)
            t_lbl = QLabel(e.title)
            t_lbl.setStyleSheet(f"font-size: {T_SMALL}px; color: {TEXT};")
            t_lbl.setWordWrap(True)
            r.addWidget(t_lbl, 1)
            val_col = QVBoxLayout()
            val_col.setSpacing(1)
            v_lbl = QLabel(e.detail)
            v_lbl.setAlignment(Qt.AlignmentFlag.AlignRight)
            v_lbl.setWordWrap(True)
            v_lbl.setStyleSheet(f"font-size: {T_SMALL}px; font-weight: 700; color: {color};")
            tm_lbl = QLabel(e.time_text)
            tm_lbl.setAlignment(Qt.AlignmentFlag.AlignRight)
            tm_lbl.setStyleSheet(f"font-size: {T_CAPTION}px; color: {TEXT_DIM};")
            val_col.addWidget(v_lbl)
            val_col.addWidget(tm_lbl)
            r.addLayout(val_col)
            self._rows.addLayout(r)
        self._rows.addStretch(1)

    def retranslate(self) -> None:
        self.recent_title.setText(tr("dash_recent_title"))
        self._render()


class ProcessLoadWidget(QFrame):
    """Top active processes list with resource utilization."""

    view_all_clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        card_shadow(self)
        self.setStyleSheet(
            f"QFrame#card {{ background: {PANEL}; border: 1px solid {BORDER}; "
            f"border-radius: {RADIUS_LG}px; }} QFrame#card:hover {{ border-color: {BORDER_HI}; }}"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(SPACING_LG, SPACING_MD, SPACING_LG, SPACING_MD)
        layout.setSpacing(SPACING_SM)

        head = QHBoxLayout()
        title = QLabel(tr("dash_proc_title"))
        title.setStyleSheet(f"font-size: {T_SMALL}px; font-weight: 700; color: {TEXT};")
        head.addWidget(title)
        self.proc_title = title
        head.addStretch(1)

        more_btn = QPushButton(tr("dash_proc_more"))
        more_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        more_btn.setStyleSheet(f"background: transparent; border: none; color: {ACCENT}; font-size: {T_SMALL}px; font-weight: 600;")
        more_btn.clicked.connect(self.view_all_clicked.emit)
        head.addWidget(more_btn)
        self.more_button = more_btn
        layout.addLayout(head)

        self._rows_box = QVBoxLayout()
        self._rows_box.setSpacing(SPACING_SM)
        layout.addLayout(self._rows_box)
        layout.addStretch(1)
        self.set_rows([])

    def set_rows(self, procs: list[tuple[str, float, int]]) -> None:
        """Show the top processes: (name, cpu %, memory in MB)."""
        while self._rows_box.count():
            item = self._rows_box.takeAt(0)
            if item is None:
                continue
            lay = item.layout()
            if lay is not None:
                while lay.count():
                    child = lay.takeAt(0)
                    if child is None:
                        continue
                    w = child.widget()
                    if w is not None:
                        w.deleteLater()
            else:
                widget = item.widget()
                if widget is not None:
                    widget.deleteLater()
        if not procs:
            empty = QLabel("…")
            empty.setStyleSheet(f"font-size: {T_SMALL}px; color: {TEXT_DIM};")
            self._rows_box.addWidget(empty)
            return
        for name, cpu, mem_mb in procs:
            row = QHBoxLayout()
            row.setSpacing(SPACING_SM)
            dot = QLabel("●")
            dot.setStyleSheet(f"color: {ACCENT}; font-size: {T_CAPTION}px;")
            row.addWidget(dot)

            n_lbl = QLabel(name)
            n_lbl.setStyleSheet(f"font-size: {T_SMALL}px; font-weight: 600; color: {TEXT};")
            row.addWidget(n_lbl, 1)

            c_lbl = QLabel(f"{cpu:.1f}%")
            c_lbl.setMinimumWidth(ls(48))
            c_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            c_lbl.setStyleSheet(
                f"font-size: {T_SMALL}px; font-weight: 700; color: {DANGER};" if cpu > 10
                else f"font-size: {T_SMALL}px; font-weight: 600; color: {TEXT_DIM};"
            )
            row.addWidget(c_lbl)

            mem = f"{mem_mb / 1024:.1f} GB" if mem_mb >= 1024 else f"{mem_mb:.0f} MB"
            m_lbl = QLabel(mem)
            m_lbl.setMinimumWidth(ls(60))
            m_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            m_lbl.setStyleSheet(f"font-size: {T_SMALL}px; font-weight: 600; color: {TEXT_DIM};")
            row.addWidget(m_lbl)
            self._rows_box.addLayout(row)

    def retranslate(self) -> None:
        self.proc_title.setText(tr("dash_proc_title"))
        self.more_button.setText(tr("dash_proc_more"))


class NetworkWidget(QFrame):
    """Network connection status, speeds and diagnostics."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        card_shadow(self)
        self.setStyleSheet(
            f"QFrame#card {{ background: {PANEL}; border: 1px solid {BORDER}; "
            f"border-radius: {RADIUS_LG}px; }} QFrame#card:hover {{ border-color: {BORDER_HI}; }}"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(SPACING_LG, SPACING_MD, SPACING_LG, SPACING_MD)
        layout.setSpacing(SPACING_SM)

        title = QLabel(tr("dash_net_title"))
        title.setStyleSheet(f"font-size: {T_SMALL}px; font-weight: 700; color: {TEXT};")
        layout.addWidget(title)
        self.net_title = title

        top_row = QHBoxLayout()
        top_row.setSpacing(SPACING_SM)
        net_icon = QLabel()
        net_icon.setPixmap(glyph("network", C1).scaled(18, 18, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        top_row.addWidget(net_icon)

        conn_info = QVBoxLayout()
        conn_info.setSpacing(1)
        self.name_label = QLabel("Ethernet")
        self.name_label.setStyleSheet(f"font-size: {T_SMALL}px; font-weight: 700; color: {TEXT};")
        self.ping_label = QLabel(tr("dash_ping_none"))
        self.ping_label.setStyleSheet(f"font-size: {T_CAPTION}px; color: {TEXT_DIM};")
        conn_info.addWidget(self.name_label)
        conn_info.addWidget(self.ping_label)
        top_row.addLayout(conn_info, 1)

        speed_box = QHBoxLayout()
        speed_box.setSpacing(SPACING_MD)
        
        down_col = QVBoxLayout()
        down_col.setSpacing(1)
        d_lbl = QLabel(tr("dash_net_download"))
        d_lbl.setStyleSheet(f"font-size: {T_CAPTION}px; color: {TEXT_DIM};")
        self.down_val = QLabel("—")
        self.down_val.setStyleSheet(f"font-size: {T_SMALL}px; font-weight: 700; color: {C2};")
        down_col.addWidget(d_lbl)
        down_col.addWidget(self.down_val)
        speed_box.addLayout(down_col)
        self.down_caption = d_lbl

        up_col = QVBoxLayout()
        up_col.setSpacing(1)
        u_lbl = QLabel(tr("dash_net_upload"))
        u_lbl.setStyleSheet(f"font-size: {T_CAPTION}px; color: {TEXT_DIM};")
        self.up_val = QLabel("—")
        self.up_val.setStyleSheet(f"font-size: {T_SMALL}px; font-weight: 700; color: {WARN};")
        up_col.addWidget(u_lbl)
        up_col.addWidget(self.up_val)
        speed_box.addLayout(up_col)
        self.up_caption = u_lbl

        top_row.addLayout(speed_box)
        layout.addLayout(top_row)

        # Diagnostics pills
        diag_row = QHBoxLayout()
        diag_row.setSpacing(SPACING_SM)
        self.diag_pills: list[QLabel] = []
        for item_key in ("dash_net_internet", "dash_net_dns", "dash_net_gateway", "dash_net_loss", "dash_net_latency"):
            p = QLabel(f"✓ {tr(item_key, pct=0)}")
            p.setStyleSheet(f"font-size: {T_CAPTION}px; font-weight: 600; color: {OK}; background: {PANEL_ALT}; border: 1px solid {BORDER}; border-radius: {RADIUS_SM}px; padding: 2px 5px;")
            diag_row.addWidget(p)
            p.hide()  # no live diagnostics on the dashboard (run them on the Network page)
            self.diag_pills.append(p)
        diag_row.addStretch(1)
        layout.addLayout(diag_row)

    def retranslate(self) -> None:
        self.net_title.setText(tr("dash_net_title"))
        self.down_caption.setText(tr("dash_net_download"))
        self.up_caption.setText(tr("dash_net_upload"))
        keys = ("dash_net_internet", "dash_net_dns", "dash_net_gateway", "dash_net_loss", "dash_net_latency")
        for pill, key in zip(self.diag_pills, keys, strict=False):
            pill.setText(f"✓ {tr(key, pct=0)}")


class NotificationsWidget(QFrame):
    """Recent notification highlights list."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        card_shadow(self)
        self.setStyleSheet(
            f"QFrame#card {{ background: {PANEL}; border: 1px solid {BORDER}; "
            f"border-radius: {RADIUS_LG}px; }} QFrame#card:hover {{ border-color: {BORDER_HI}; }}"
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(SPACING_LG, SPACING_MD, SPACING_LG, SPACING_MD)
        layout.setSpacing(SPACING_SM)

        title = QLabel(tr("dash_notif_title"))
        title.setStyleSheet(f"font-size: {T_SMALL}px; font-weight: 700; color: {TEXT};")
        layout.addWidget(title)
        self.notif_title = title

        self._rows = QVBoxLayout()
        self._rows.setSpacing(SPACING_SM)
        layout.addLayout(self._rows)
        layout.addStretch(1)
        self._live: str = ""
        self._log = ActivityLog.instance()
        self._log.changed.connect(self._render)
        self._render()

    def set_live_warning(self, text: str) -> None:
        if text != self._live:
            self._live = text
            self._render()

    def _render(self) -> None:
        _clear_layout(self._rows)
        items = []
        if self._live:
            items.append(("warning", WARN, self._live, "", ""))
        # Warnings AND errors — a failed operation must be visible here too.
        events = self._log.entries(level="warn", limit=3) + self._log.entries(level="error", limit=3)
        for e in sorted(events, key=lambda e: e.ts, reverse=True):
            color, icon = _activity_style(e.level)
            items.append((icon, color, e.title, e.detail, e.time_text))
        # An empty notifications card just wastes space — hide it instead.
        self.setVisible(bool(items))
        if not items:
            empty = QLabel(tr("notif_empty"))
            empty.setStyleSheet(f"font-size: {T_SMALL}px; color: {TEXT_DIM};")
            self._rows.addWidget(empty)
            return
        for ic, col, head_txt, sub_txt, time_str in items[:4]:
            r = QHBoxLayout()
            r.setSpacing(SPACING_SM)
            i_lbl = QLabel()
            i_lbl.setPixmap(glyph(ic, col).scaled(14, 14, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
            r.addWidget(i_lbl)
            col_box = QVBoxLayout()
            col_box.setSpacing(1)
            h = QLabel(head_txt)
            h.setWordWrap(True)
            h.setStyleSheet(f"font-size: {T_SMALL}px; font-weight: 600; color: {TEXT};")
            col_box.addWidget(h)
            if sub_txt:
                sl = QLabel(sub_txt)
                sl.setStyleSheet(f"font-size: {T_CAPTION}px; color: {TEXT_DIM};")
                col_box.addWidget(sl)
            r.addLayout(col_box, 1)
            if time_str:
                t = QLabel(time_str)
                t.setStyleSheet(f"font-size: {T_CAPTION}px; color: {TEXT_DIM};")
                r.addWidget(t)
            self._rows.addLayout(r)

    def retranslate(self) -> None:
        self.notif_title.setText(tr("dash_notif_title"))
        self._render()

