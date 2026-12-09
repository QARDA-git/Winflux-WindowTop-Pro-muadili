"""Clickable floating badges anchored to managed windows:
- PinBadge: tiny red pushpin badge at top-right of pinned windows (DeskPins style)
- GhostExitBadge: clickable pill at top edge of click-through windows to exit Ghost Mode
"""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QLabel, QHBoxLayout, QWidget

from src.win32_api.dwm import get_extended_frame_bounds
from src.win32_api.user32 import (
    is_valid_window,
    is_window_minimized,
    is_window_visible,
    make_window_no_activate,
)


class PinBadge(QWidget):
    """Small clickable red pin badge anchored to the top-right corner of a pinned window."""

    def __init__(self, target_hwnd: int, on_unpin: Callable[[int], None]) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.target_hwnd = target_hwnd
        self._on_unpin = on_unpin
        self._hovered = False

        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setFixedSize(22, 22)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Sabitlemeyi Kaldır (Tıkla)")

    def showEvent(self, event) -> None:
        super().showEvent(event)
        make_window_no_activate(int(self.winId()))

    def enterEvent(self, event) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._on_unpin(self.target_hwnd)
            event.accept()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Red circular badge
        bg = QColor("#EF4444") if not self._hovered else QColor("#DC2626")
        painter.setBrush(bg)
        painter.setPen(QPen(QColor(255, 255, 255, 220), 1.5))
        painter.drawEllipse(2, 2, 18, 18)

        # Crisp white pin glyph inside
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#FFFFFF"))
        # Pin head
        painter.drawEllipse(8, 5, 6, 6)
        # Pin needle
        path = QPainterPath()
        path.moveTo(10, 10)
        path.lineTo(12, 10)
        path.lineTo(11, 17)
        path.closeSubpath()
        painter.drawPath(path)

    def sync_position(self) -> bool:
        """Align badge with top-right titlebar area of target_hwnd. Return False if window is gone."""
        if not is_valid_window(self.target_hwnd):
            self.hide()
            return False
        if not is_window_visible(self.target_hwnd) or is_window_minimized(self.target_hwnd):
            self.hide()
            return True
        rect = get_extended_frame_bounds(self.target_hwnd)
        if not rect:
            self.hide()
            return True
        left, top, right, _bottom = rect
        # Place neatly near top-right (just left of minimize/maximize/close buttons)
        x = max(left + 8, right - 158)
        y = top + 5
        self.move(QPoint(x, y))
        if not self.isVisible():
            self.show()
        return True


class GhostExitBadge(QWidget):
    """Clickable floating pill anchored to the top edge of a click-through window."""

    def __init__(self, target_hwnd: int, on_exit_ghost: Callable[[int], None]) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.target_hwnd = target_hwnd
        self._on_exit_ghost = on_exit_ghost
        self._hovered = False

        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Tıklama geçirgenliğini kapat (Ctrl+Alt+G)")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 4, 10, 4)
        self._label = QLabel("👻 Hayalet Moddan Çık")
        self._label.setStyleSheet("color: #F8FAFC; font-size: 11px; font-weight: 600;")
        layout.addWidget(self._label)
        self.adjustSize()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        make_window_no_activate(int(self.winId()))

    def enterEvent(self, event) -> None:
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._on_exit_ghost(self.target_hwnd)
            event.accept()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bg = QColor(124, 58, 237, 235) if self._hovered else QColor(91, 33, 182, 220)
        painter.setBrush(bg)
        painter.setPen(QPen(QColor(221, 214, 254, 190), 1.2))
        painter.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 11, 11)

    def sync_position(self) -> bool:
        if not is_valid_window(self.target_hwnd):
            self.hide()
            return False
        if not is_window_visible(self.target_hwnd) or is_window_minimized(self.target_hwnd):
            self.hide()
            return True
        rect = get_extended_frame_bounds(self.target_hwnd)
        if not rect:
            self.hide()
            return True
        left, top, right, _bottom = rect
        cx = left + (right - left) // 2
        x = cx - self.width() // 2
        y = max(0, top - 2)
        self.move(QPoint(x, y))
        if not self.isVisible():
            self.show()
        return True
