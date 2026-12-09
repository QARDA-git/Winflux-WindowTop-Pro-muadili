"""Live Window Shrink / Picture-in-Picture (PiP) using Windows DWM Thumbnail API."""

from __future__ import annotations

import logging
from typing import Callable, Dict, Optional

from PySide6.QtCore import QPoint, QRect, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from src.core.window_state import WindowStateManager
from src.win32_api.dwm import (
    query_thumbnail_source_size,
    register_thumbnail,
    set_rounded_corners,
    unregister_thumbnail,
    update_thumbnail_properties,
)
from src.win32_api.user32 import (
    WS_EX_LAYERED,
    WS_EX_TRANSPARENT,
    bring_to_front,
    get_ex_style,
    get_foreground_window,
    get_monitor_work_area,
    get_window_opacity,
    get_window_title,
    is_manageable_window,
    is_valid_window,
    send_to_bottom,
    set_ex_style,
    set_window_opacity,
)

logger = logging.getLogger(__name__)

HEADER_HEIGHT = 28
RESIZE_MARGIN = 10


class PiPWindow(QWidget):
    """Frameless, always-on-top, draggable & resizable live DWM Thumbnail PiP frame."""

    def __init__(
        self,
        src_hwnd: int,
        on_restore: Callable[[int], None],
        initial_pos: Optional[QPoint] = None,
    ) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool,
        )
        self.src_hwnd = src_hwnd
        self._on_restore = on_restore
        self._thumb_handle: Optional[int] = None
        self._drag_offset: Optional[QPoint] = None
        self._resizing = False
        self._resize_start_pos: Optional[QPoint] = None
        self._resize_start_geom: Optional[QRect] = None
        self._mouse_moved = False

        self.setMinimumSize(200, 140)
        self.resize(360, 230)
        self.setMouseTracking(True)
        self.setStyleSheet("background-color: #0F172A;")

        title = get_window_title(src_hwnd) or f"Pencere {src_hwnd}"
        short_title = title if len(title) <= 32 else title[:29] + "..."

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Compact sleek header bar
        header = QWidget(self)
        header.setFixedHeight(HEADER_HEIGHT)
        header.setStyleSheet(
            "background-color: #1E293B; border-bottom: 1px solid #334155;"
        )
        h_layout = QHBoxLayout(header)
        h_layout.setContentsMargins(10, 0, 6, 0)
        h_layout.setSpacing(6)

        lbl = QLabel(f"📺 {short_title}")
        lbl.setStyleSheet("color: #F1F5F9; font-size: 11px; font-weight: 600; background: transparent;")
        h_layout.addWidget(lbl, 1)

        btn_restore = QPushButton("↗ Geri Yükle")
        btn_restore.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_restore.setFixedHeight(20)
        btn_restore.setStyleSheet(
            "QPushButton { background-color: #0284C7; color: white; border: none; "
            "border-radius: 4px; padding: 0 8px; font-size: 10px; font-weight: 600; }"
            "QPushButton:hover { background-color: #0369A1; }"
        )
        btn_restore.clicked.connect(lambda: self._on_restore(self.src_hwnd))
        h_layout.addWidget(btn_restore)

        root.addWidget(header)
        root.addStretch(1)

        if initial_pos is not None:
            self.move(initial_pos)

    def start_thumbnail(self) -> bool:
        self.show()
        dest_hwnd = int(self.winId())
        set_rounded_corners(dest_hwnd)
        self._thumb_handle = register_thumbnail(dest_hwnd, self.src_hwnd)
        if not self._thumb_handle:
            self.hide()
            return False

        # Adjust initial aspect ratio to match source window
        src_w, src_h = query_thumbnail_source_size(self._thumb_handle)
        if src_w > 0 and src_h > 0:
            target_w = 360
            target_h = max(140, min(320, int(target_w * src_h / src_w) + HEADER_HEIGHT))
            self.resize(target_w, target_h)

        self._update_thumbnail_rect()
        return True

    def _update_thumbnail_rect(self) -> None:
        if not self._thumb_handle:
            return
        dpr = self.devicePixelRatioF()
        left = int(2 * dpr)
        top = int(HEADER_HEIGHT * dpr)
        right = int((self.width() - 2) * dpr)
        bottom = int((self.height() - 2) * dpr)
        if right > left and bottom > top:
            update_thumbnail_properties(
                self._thumb_handle,
                (left, top, right, bottom),
                opacity=255,
                visible=True,
                client_area_only=False,
            )

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._update_thumbnail_rect()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        # Subtle border
        p.setPen(QPen(QColor("#38BDF8"), 1.5))
        p.drawRect(0, 0, self.width() - 1, self.height() - 1)
        # Bottom-right resize grip indicator
        w, h = self.width(), self.height()
        p.setPen(QPen(QColor("#94A3B8"), 1.4))
        p.drawLine(w - 10, h - 3, w - 3, h - 10)
        p.drawLine(w - 6, h - 3, w - 3, h - 6)

    def _in_resize_corner(self, pos: QPoint) -> bool:
        return pos.x() >= self.width() - RESIZE_MARGIN - 6 and pos.y() >= self.height() - RESIZE_MARGIN - 6

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint()
            self._mouse_moved = False
            if self._in_resize_corner(pos):
                self._resizing = True
                self._resize_start_pos = event.globalPosition().toPoint()
                self._resize_start_geom = self.geometry()
            else:
                self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event) -> None:
        pos = event.position().toPoint()
        if self._resizing and self._resize_start_pos and self._resize_start_geom:
            delta = event.globalPosition().toPoint() - self._resize_start_pos
            new_w = max(self.minimumWidth(), self._resize_start_geom.width() + delta.x())
            new_h = max(self.minimumHeight(), self._resize_start_geom.height() + delta.y())
            self.resize(new_w, new_h)
            self._mouse_moved = True
        elif self._drag_offset is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            target = event.globalPosition().toPoint() - self._drag_offset
            if (target - self.pos()).manhattanLength() > 4:
                self._mouse_moved = True
            self.move(target)
        else:
            if self._in_resize_corner(pos):
                self.setCursor(Qt.CursorShape.SizeFDiagCursor)
            else:
                self.setCursor(Qt.CursorShape.OpenHandCursor)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            was_click = not self._mouse_moved and not self._resizing and event.position().y() > HEADER_HEIGHT
            self._drag_offset = None
            self._resizing = False
            if was_click:
                # Clicking on the live preview body restores the original window
                self._on_restore(self.src_hwnd)
            event.accept()

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._on_restore(self.src_hwnd)
            event.accept()

    def cleanup(self) -> None:
        if self._thumb_handle:
            unregister_thumbnail(self._thumb_handle)
            self._thumb_handle = None
        self.hide()
        self.deleteLater()


class PiPShrinkFeature:
    """Manages live DWM Thumbnail PiP windows and restores original windows cleanly."""

    def __init__(self, state: WindowStateManager) -> None:
        self.state = state
        self._pips: Dict[int, PiPWindow] = {}
        self._saved_attrs: Dict[int, tuple[int, int]] = {}  # hwnd -> (orig_ex_style, orig_opacity)

        self._watch_timer = QTimer()
        self._watch_timer.setInterval(500)
        self._watch_timer.timeout.connect(self._check_sources)
        self._watch_timer.start()

    def shrink_active(self) -> bool:
        hwnd = get_foreground_window()
        if not is_manageable_window(hwnd):
            return False
        return self.toggle_shrink(hwnd)

    def toggle_shrink(self, hwnd: int) -> bool:
        if hwnd in self._pips:
            self.restore(hwnd)
            return True
        return self.shrink(hwnd)

    def shrink(self, hwnd: int) -> bool:
        if not is_valid_window(hwnd) or hwnd in self._pips:
            return False

        # Calculate bottom-right placement on the window's monitor (cascaded for multiple PiPs)
        left, top, right, bottom = get_monitor_work_area(hwnd)
        offset = len(self._pips) * 28
        init_x = max(left + 16, right - 380 - offset)
        init_y = max(top + 16, bottom - 250 - offset)

        pip = PiPWindow(hwnd, self.restore, initial_pos=QPoint(init_x, init_y))
        if not pip.start_thumbnail():
            pip.cleanup()
            return False

        # Keep original window alive for DWM live rendering, but invisible & non-interactive
        orig_ex = get_ex_style(hwnd)
        orig_op = get_window_opacity(hwnd)
        self._saved_attrs[hwnd] = (orig_ex, orig_op)

        set_ex_style(hwnd, orig_ex | WS_EX_LAYERED | WS_EX_TRANSPARENT)
        set_window_opacity(hwnd, 1)
        send_to_bottom(hwnd)

        self._pips[hwnd] = pip
        self.state.update(hwnd, shrunk=True)
        return True

    def restore(self, hwnd: int) -> None:
        pip = self._pips.pop(hwnd, None)
        if pip is not None:
            pip.cleanup()

        saved = self._saved_attrs.pop(hwnd, None)
        if is_valid_window(hwnd):
            if saved is not None:
                orig_ex, orig_op = saved
                # Restore original transparency & clickability
                set_ex_style(hwnd, orig_ex)
                if orig_ex & WS_EX_LAYERED:
                    set_window_opacity(hwnd, orig_op)
            else:
                set_window_opacity(hwnd, 100)
            bring_to_front(hwnd)

        self.state.update(hwnd, shrunk=False)

    def _check_sources(self) -> None:
        for hwnd in list(self._pips.keys()):
            if not is_valid_window(hwnd):
                pip = self._pips.pop(hwnd, None)
                if pip:
                    pip.cleanup()
                self._saved_attrs.pop(hwnd, None)
                self.state.update(hwnd, shrunk=False)

    def reset_all(self) -> None:
        for hwnd in list(self._pips.keys()):
            self.restore(hwnd)
