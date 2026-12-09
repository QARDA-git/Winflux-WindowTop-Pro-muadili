"""Always on Top (Pin) feature + DeskPins-style interactive Pin Mode."""

from __future__ import annotations

import logging
from typing import Callable, Dict

from PySide6.QtCore import QObject, QPoint, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from src.core.config import ConfigManager
from src.core.window_state import WindowStateManager
from src.ui.pin_badge import PinBadge
from src.win32_api.user32 import (
    get_foreground_window,
    get_root_window_at_point,
    get_virtual_screen_rect,
    is_manageable_window,
    is_valid_window,
    is_window_topmost,
    set_window_topmost,
)

logger = logging.getLogger(__name__)


def _create_pin_cursor() -> QCursor:
    """Render a crisp red pushpin cursor icon dynamically."""
    size = 32
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)

    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    # Needle pointing to bottom-left hotspot (4, 28)
    p.setPen(QPen(QColor("#1E293B"), 2.5))
    p.drawLine(4, 28, 14, 18)
    p.setPen(QPen(QColor("#E2E8F0"), 1.2))
    p.drawLine(4, 28, 14, 18)

    # Pin collar
    p.setPen(QPen(QColor("#991B1B"), 1.2))
    p.setBrush(QColor("#EF4444"))
    collar = QPainterPath()
    collar.moveTo(10, 14)
    collar.lineTo(18, 22)
    collar.lineTo(22, 18)
    collar.lineTo(14, 10)
    collar.closeSubpath()
    p.drawPath(collar)

    # Pin head
    p.setBrush(QColor("#DC2626"))
    p.drawEllipse(15, 4, 13, 13)
    # Specular highlight
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(255, 255, 255, 140))
    p.drawEllipse(18, 6, 4, 4)

    p.end()
    return QCursor(pix, 4, 28)


class PinModeOverlay(QWidget):
    """Fullscreen invisible capture layer with pushpin cursor (DeskPins style)."""

    def __init__(self, on_pick_point: Callable[[int, int], None]) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool,
        )
        self._on_pick_point = on_pick_point
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setCursor(_create_pin_cursor())

    def activate(self) -> None:
        vx, vy, vw, vh = get_virtual_screen_rect()
        self.setGeometry(vx, vy, vw, vh)
        self.show()
        self.raise_()
        self.activateWindow()

    def paintEvent(self, event) -> None:
        # 1/255 alpha tint so Windows delivers mouse events across the entire screen
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(0, 0, 0, 1))

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.globalPosition().toPoint()
            self.hide()
            # Wait 30ms so overlay is completely gone before WindowFromPoint lookup
            QTimer.singleShot(30, lambda: self._on_pick_point(pos.x(), pos.y()))
            event.accept()
        elif event.button() == Qt.MouseButton.RightButton:
            self.hide()
            event.accept()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.hide()
            event.accept()


class AlwaysOnTopFeature(QObject):
    """Manages Always on Top state, red pin badges, and DeskPins Pin Mode."""

    def __init__(self, state: WindowStateManager, config: ConfigManager) -> None:
        super().__init__()
        self.state = state
        self.config = config
        self._badges: Dict[int, PinBadge] = {}
        self._pin_overlay = PinModeOverlay(self._handle_pin_mode_click)

        self._sync_timer = QTimer(self)
        self._sync_timer.setInterval(80)
        self._sync_timer.timeout.connect(self._sync_badges)
        self._sync_timer.start()

    def toggle_active(self) -> bool:
        hwnd = get_foreground_window()
        if not is_manageable_window(hwnd):
            return False
        return self.toggle(hwnd)

    def toggle(self, hwnd: int) -> bool:
        currently = is_window_topmost(hwnd)
        return self.set_pinned(hwnd, not currently)

    def set_pinned(self, hwnd: int, pinned: bool) -> bool:
        if not is_valid_window(hwnd):
            return False
        if not set_window_topmost(hwnd, pinned):
            return False
        self.state.update(hwnd, pinned=pinned)
        if pinned:
            self._ensure_badge(hwnd)
        else:
            self._remove_badge(hwnd)
        return True

    def start_pin_mode(self) -> None:
        """Enter DeskPins mode: cursor turns into a red pin; click any window to pin it."""
        self._pin_overlay.activate()

    def _handle_pin_mode_click(self, x: int, y: int) -> None:
        hwnd = get_root_window_at_point(x, y)
        if hwnd and is_manageable_window(hwnd):
            self.toggle(hwnd)

    def _ensure_badge(self, hwnd: int) -> None:
        if not self.config.get("show_pin_badges", True):
            return
        if hwnd not in self._badges:
            badge = PinBadge(hwnd, lambda h: self.set_pinned(h, False))
            self._badges[hwnd] = badge
        self._badges[hwnd].sync_position()

    def _remove_badge(self, hwnd: int) -> None:
        badge = self._badges.pop(hwnd, None)
        if badge is not None:
            badge.hide()
            badge.deleteLater()

    def _sync_badges(self) -> None:
        show_badges = bool(self.config.get("show_pin_badges", True))
        if not show_badges:
            for hwnd in list(self._badges.keys()):
                self._remove_badge(hwnd)
            return

        # Create missing badges if user re-enabled setting
        for info in self.state.pinned_windows():
            if info.hwnd not in self._badges:
                self._ensure_badge(info.hwnd)

        for hwnd in list(self._badges.keys()):
            badge = self._badges[hwnd]
            if not badge.sync_position():
                self._remove_badge(hwnd)

    def reset_all(self) -> None:
        for info in list(self.state.pinned_windows()):
            set_window_topmost(info.hwnd, False)
            self.state.update(info.hwnd, pinned=False)
        for hwnd in list(self._badges.keys()):
            self._remove_badge(hwnd)
