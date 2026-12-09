"""Active Window Border Highlight (Focus Border) feature."""

from __future__ import annotations

from PySide6.QtCore import QRect, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget

from src.core.config import ConfigManager
from src.win32_api.dwm import get_extended_frame_bounds
from src.win32_api.user32 import (
    get_foreground_window,
    is_manageable_window,
    is_window_maximized,
    is_window_minimized,
    make_window_click_through_overlay,
)


class FocusBorderOverlay(QWidget):
    """Click-through transparent overlay that paints a crisp colored border around the active window."""

    def __init__(self, config: ConfigManager) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus
            | Qt.WindowType.WindowTransparentForInput,
        )
        self.config = config
        self._last_rect: tuple[int, int, int, int] | None = None

        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)

        self._timer = QTimer(self)
        self._timer.setInterval(45)
        self._timer.timeout.connect(self._track_foreground)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        make_window_click_through_overlay(int(self.winId()))

    def refresh_config(self) -> None:
        enabled = bool(self.config.get("focus_border_enabled", False))
        if enabled:
            if not self._timer.isActive():
                self._timer.start()
            self.update()
        else:
            self._timer.stop()
            self.hide()

    def set_enabled(self, enabled: bool) -> None:
        self.config.set("focus_border_enabled", bool(enabled))
        self.refresh_config()

    def _track_foreground(self) -> None:
        if not self.config.get("focus_border_enabled", False):
            self.hide()
            return

        hwnd = get_foreground_window()
        if not is_manageable_window(hwnd) or is_window_minimized(hwnd) or is_window_maximized(hwnd):
            self.hide()
            self._last_rect = None
            return

        rect = get_extended_frame_bounds(hwnd)
        if not rect:
            self.hide()
            return

        left, top, right, bottom = rect
        w = right - left
        h = bottom - top
        if w < 40 or h < 40:
            self.hide()
            return

        pad = max(1, int(self.config.get("focus_border_width", 2)))
        target = (left - pad, top - pad, w + pad * 2, h + pad * 2)
        if target != self._last_rect:
            self._last_rect = target
            self.setGeometry(QRect(*target))
            self.update()
        if not self.isVisible():
            self.show()

    def paintEvent(self, event) -> None:
        color = QColor(str(self.config.get("focus_border_color", "#38BDF8")))
        if not color.isValid():
            color = QColor("#38BDF8")
        width = max(1, min(8, int(self.config.get("focus_border_width", 2))))

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pen = QPen(color, width)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        half = max(1, width // 2)
        painter.drawRoundedRect(
            self.rect().adjusted(half, half, -half - 1, -half - 1),
            8,
            8,
        )
