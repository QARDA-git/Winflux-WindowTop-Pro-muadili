"""Modern semi-transparent Floating Control Capsule (WindowTop Pro toolbar)."""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, QRect, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSlider,
    QWidget,
)

from src.core.config import ConfigManager
from src.core.window_state import WindowStateManager
from src.win32_api.dwm import get_extended_frame_bounds
from src.win32_api.user32 import (
    get_cursor_pos,
    get_foreground_window,
    get_window_opacity,
    is_manageable_window,
    is_valid_window,
    is_window_click_through,
    is_window_minimized,
    is_window_topmost,
    make_window_no_activate,
)


class FloatingToolbar(QWidget):
    """Sleek frosted-dark floating capsule that appears at the top-center of the active window."""

    def __init__(
        self,
        config: ConfigManager,
        state: WindowStateManager,
        on_toggle_pin: Callable[[int], None],
        on_set_opacity: Callable[[int, int], None],
        on_toggle_ghost: Callable[[int], None],
        on_toggle_pip: Callable[[int], None],
        on_toggle_dark: Callable[[int], None],
        on_snap: Callable[[int, str], None],
    ) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.config = config
        self.state = state
        self._on_toggle_pin = on_toggle_pin
        self._on_set_opacity = on_set_opacity
        self._on_toggle_ghost = on_toggle_ghost
        self._on_toggle_pip = on_toggle_pip
        self._on_toggle_dark = on_toggle_dark
        self._on_snap = on_snap

        self._target_hwnd: int = 0
        self._menu_open: bool = False
        self._forced_visible: bool = False
        self._updating_ui: bool = False

        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setWindowOpacity(0.0)

        self._build_ui()

        self._fade_anim = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade_anim.setDuration(160)
        self._fade_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade_anim.finished.connect(self._on_fade_finished)

        self._hide_delay = QTimer(self)
        self._hide_delay.setSingleShot(True)
        self._hide_delay.setInterval(420)
        self._hide_delay.timeout.connect(self._fade_out)

        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(90)
        self._poll_timer.timeout.connect(self._check_hover_trigger)
        self._poll_timer.start()

    def _build_ui(self) -> None:
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 5, 10, 5)
        layout.setSpacing(6)

        btn_style = (
            "QPushButton { background-color: rgba(255,255,255,0.08); color: #F1F5F9; "
            "border: 1px solid rgba(255,255,255,0.10); border-radius: 12px; "
            "padding: 3px 8px; font-size: 12px; font-weight: 600; }"
            "QPushButton:hover { background-color: rgba(56,189,248,0.28); border-color: #38BDF8; }"
            "QPushButton:checked { background-color: #EF4444; color: #FFFFFF; border-color: #FCA5A5; }"
        )

        self._btn_pin = QPushButton("📌")
        self._btn_pin.setCheckable(True)
        self._btn_pin.setToolTip("Her Zaman Üstte (Ctrl+Alt+T)")
        self._btn_pin.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_pin.setStyleSheet(btn_style)
        self._btn_pin.clicked.connect(self._handle_pin)
        layout.addWidget(self._btn_pin)

        # Opacity slider + readout
        self._slider = QSlider(Qt.Orientation.Horizontal)
        self._slider.setRange(15, 100)
        self._slider.setValue(100)
        self._slider.setFixedWidth(74)
        self._slider.setToolTip("Pencere Şeffaflığı (%15 - %100)")
        self._slider.setStyleSheet(
            "QSlider::groove:horizontal { height: 4px; background: rgba(255,255,255,0.20); border-radius: 2px; }"
            "QSlider::handle:horizontal { background: #38BDF8; width: 12px; height: 12px; "
            "margin: -4px 0; border-radius: 6px; }"
            "QSlider::sub-page:horizontal { background: #38BDF8; border-radius: 2px; }"
        )
        self._slider.valueChanged.connect(self._handle_opacity)
        layout.addWidget(self._slider)

        self._lbl_op = QLabel("100%")
        self._lbl_op.setFixedWidth(34)
        self._lbl_op.setStyleSheet("color: #CBD5E1; font-size: 11px; font-weight: 600;")
        layout.addWidget(self._lbl_op)

        self._btn_ghost = QPushButton("👻")
        self._btn_ghost.setCheckable(True)
        self._btn_ghost.setToolTip("Tıklama Geçirgenliği / Hayalet Mod (Ctrl+Alt+G)")
        self._btn_ghost.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_ghost.setStyleSheet(btn_style)
        self._btn_ghost.clicked.connect(self._handle_ghost)
        layout.addWidget(self._btn_ghost)

        self._btn_pip = QPushButton("📺")
        self._btn_pip.setToolTip("Canlı PiP Küçültme (Ctrl+Alt+P)")
        self._btn_pip.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_pip.setStyleSheet(btn_style)
        self._btn_pip.clicked.connect(self._handle_pip)
        layout.addWidget(self._btn_pip)

        self._btn_dark = QPushButton("🌙")
        self._btn_dark.setCheckable(True)
        self._btn_dark.setToolTip("Karanlık Mod Zorla (Ctrl+Alt+D)")
        self._btn_dark.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_dark.setStyleSheet(btn_style)
        self._btn_dark.clicked.connect(self._handle_dark)
        layout.addWidget(self._btn_dark)

        self._btn_snap = QPushButton("⊞")
        self._btn_snap.setToolTip("Pencere Yerleşim Izgarası (Snap / Grid)")
        self._btn_snap.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_snap.setStyleSheet(btn_style)
        self._btn_snap.clicked.connect(self._show_snap_menu)
        layout.addWidget(self._btn_snap)

        self.adjustSize()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        make_window_no_activate(int(self.winId()))

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(QColor(15, 23, 42, 228))
        p.setPen(QPen(QColor(148, 163, 184, 95), 1.2))
        p.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 16, 16)

    def toggle_for_active_window(self) -> None:
        """Hotkey toggle (Ctrl+Alt+Space) to immediately reveal/hide the toolbar."""
        if self.isVisible() and self.windowOpacity() > 0.5:
            self._forced_visible = False
            self._fade_out()
            return
        hwnd = get_foreground_window()
        if is_manageable_window(hwnd):
            self._target_hwnd = hwnd
            self._forced_visible = True
            self._position_and_show(hwnd)

    def _check_hover_trigger(self) -> None:
        if not self.config.get("floating_toolbar_enabled", True):
            if self.isVisible():
                self.hide()
            return
        if self._menu_open:
            return

        cx, cy = get_cursor_pos()

        # Keep visible if mouse is hovering over the toolbar itself
        if self.isVisible():
            g = self.geometry().adjusted(-12, -8, 12, 12)
            if g.contains(QPoint(cx, cy)):
                self._hide_delay.stop()
                self._forced_visible = False
                return

        fg = get_foreground_window()
        if not is_manageable_window(fg) or is_window_minimized(fg):
            if self.isVisible() and not self._hide_delay.isActive() and not self._forced_visible:
                self._hide_delay.start()
            return

        rect = get_extended_frame_bounds(fg)
        if not rect:
            return

        left, top, right, _bottom = rect
        width = right - left
        if width < 180:
            return

        # Top-center trigger zone: 200px wide x 26px tall along the top edge
        mid_x = left + width // 2
        zone = QRect(mid_x - 100, top - 6, 200, 32)
        if zone.contains(QPoint(cx, cy)):
            self._hide_delay.stop()
            self._target_hwnd = fg
            self._position_and_show(fg)
        else:
            if self.isVisible() and not self._hide_delay.isActive() and not self._forced_visible:
                self._hide_delay.start()

    def _position_and_show(self, hwnd: int) -> None:
        rect = get_extended_frame_bounds(hwnd)
        if not rect:
            return
        left, top, right, _bottom = rect
        self._sync_controls(hwnd)
        x = left + (right - left - self.width()) // 2
        y = max(2, top + 2)
        self.move(QPoint(x, y))
        if not self.isVisible() or self.windowOpacity() < 0.99:
            self._fade_in()

    def _sync_controls(self, hwnd: int) -> None:
        self._updating_ui = True
        try:
            info = self.state.get(hwnd)
            pinned = is_window_topmost(hwnd)
            ghost = is_window_click_through(hwnd)
            dark = bool(info and info.dark_mode)
            op = info.opacity if info else get_window_opacity(hwnd)

            self._btn_pin.setChecked(pinned)
            self._btn_ghost.setChecked(ghost)
            self._btn_dark.setChecked(dark)
            self._slider.setValue(max(15, min(100, op)))
            self._lbl_op.setText(f"{op}%")
        finally:
            self._updating_ui = False

    def _fade_in(self) -> None:
        self._fade_anim.stop()
        if not self.isVisible():
            self.setWindowOpacity(0.0)
            self.show()
        self._fade_anim.setStartValue(self.windowOpacity())
        self._fade_anim.setEndValue(0.96)
        self._fade_anim.start()

    def _fade_out(self) -> None:
        if self._menu_open:
            return
        self._fade_anim.stop()
        self._fade_anim.setStartValue(self.windowOpacity())
        self._fade_anim.setEndValue(0.0)
        self._fade_anim.start()

    def _on_fade_finished(self) -> None:
        if self.windowOpacity() <= 0.02:
            self.hide()

    def _handle_pin(self) -> None:
        if self._target_hwnd and is_valid_window(self._target_hwnd):
            self._on_toggle_pin(self._target_hwnd)
            self._sync_controls(self._target_hwnd)

    def _handle_opacity(self, value: int) -> None:
        if self._updating_ui:
            return
        self._lbl_op.setText(f"{value}%")
        if self._target_hwnd and is_valid_window(self._target_hwnd):
            self._on_set_opacity(self._target_hwnd, value)

    def _handle_ghost(self) -> None:
        if self._target_hwnd and is_valid_window(self._target_hwnd):
            self._on_toggle_ghost(self._target_hwnd)
            self._fade_out()

    def _handle_pip(self) -> None:
        if self._target_hwnd and is_valid_window(self._target_hwnd):
            self._on_toggle_pip(self._target_hwnd)
            self._fade_out()

    def _handle_dark(self) -> None:
        if self._target_hwnd and is_valid_window(self._target_hwnd):
            self._on_toggle_dark(self._target_hwnd)
            self._sync_controls(self._target_hwnd)

    def _show_snap_menu(self) -> None:
        if not self._target_hwnd or not is_valid_window(self._target_hwnd):
            return
        self._menu_open = True
        self._hide_delay.stop()
        menu = QMenu(self)
        menu.setStyleSheet(
            "QMenu { background-color: #1E293B; color: #F1F5F9; border: 1px solid #475569; "
            "border-radius: 8px; padding: 4px; }"
            "QMenu::item { padding: 5px 16px; border-radius: 4px; }"
            "QMenu::item:selected { background-color: #0284C7; }"
        )
        zones = [
            ("◧ Sol Yarı", "left"),
            ("◨ Sağ Yarı", "right"),
            ("◰ Sol Üst Köşe", "top_left"),
            ("◳ Sağ Üst Köşe", "top_right"),
            ("◱ Sol Alt Köşe", "bottom_left"),
            ("◲ Sağ Alt Köşe", "bottom_right"),
            ("▯ 1. Sütun (Sol 1/3)", "col_1"),
            ("▯ 2. Sütun (Orta 1/3)", "col_2"),
            ("▯ 3. Sütun (Sağ 1/3)", "col_3"),
            ("▣ Ekranı Ortala", "center"),
        ]
        for label, key in zones:
            act = menu.addAction(label)
            act.triggered.connect(lambda _checked=False, z=key: self._on_snap(self._target_hwnd, z))

        menu.exec(self._btn_snap.mapToGlobal(QPoint(0, self._btn_snap.height() + 4)))
        self._menu_open = False
        self._forced_visible = False
        self._hide_delay.start()
