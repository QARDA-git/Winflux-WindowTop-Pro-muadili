"""Click-Through / Ghost Mode feature (WS_EX_TRANSPARENT + exit badge)."""

from __future__ import annotations

from typing import Dict

from PySide6.QtCore import QObject, QTimer

from src.core.config import ConfigManager
from src.core.window_state import WindowStateManager
from src.ui.pin_badge import GhostExitBadge
from src.win32_api.user32 import (
    get_foreground_window,
    get_window_opacity,
    is_manageable_window,
    is_valid_window,
    is_window_click_through,
    set_window_click_through,
    set_window_opacity,
    set_window_topmost,
)


class ClickThroughFeature(QObject):
    """Makes windows semi-transparent and click-through with a clickable exit pill."""

    def __init__(self, state: WindowStateManager, config: ConfigManager) -> None:
        super().__init__()
        self.state = state
        self.config = config
        self._badges: Dict[int, GhostExitBadge] = {}
        self._last_ghost_hwnd: int = 0

        self._sync_timer = QTimer(self)
        self._sync_timer.setInterval(80)
        self._sync_timer.timeout.connect(self._sync_badges)
        self._sync_timer.start()

    def toggle_active(self) -> bool:
        """Toggle Ghost Mode on active window, or exit Ghost Mode on the last ghosted window."""
        hwnd = get_foreground_window()
        if hwnd and is_valid_window(hwnd) and is_window_click_through(hwnd):
            return self.set_click_through(hwnd, False)

        # If the user pressed Ctrl+Alt+G while a ghost window is active (since ghost windows
        # can't be clicked to focus), check if there's an active ghost window to toggle off
        # when the foreground window is unchanged or desktop.
        if hwnd and is_manageable_window(hwnd):
            return self.set_click_through(hwnd, True)

        if self._last_ghost_hwnd and is_valid_window(self._last_ghost_hwnd):
            return self.set_click_through(self._last_ghost_hwnd, False)
        return False

    def toggle(self, hwnd: int) -> bool:
        if not is_valid_window(hwnd):
            return False
        currently = is_window_click_through(hwnd)
        return self.set_click_through(hwnd, not currently)

    def set_click_through(self, hwnd: int, enable: bool) -> bool:
        if not is_valid_window(hwnd):
            return False

        ghost_op = int(self.config.get("ghost_opacity", 55))
        info = self.state.get_or_create(hwnd)

        if enable:
            prev_op = info.opacity if info.opacity != 100 else get_window_opacity(hwnd)
            if not set_window_click_through(hwnd, True, ghost_opacity=ghost_op):
                return False
            # Keep ghost window visible on top so click-through is immediately useful
            set_window_topmost(hwnd, True)
            self.state.update(
                hwnd,
                click_through=True,
                pre_ghost_opacity=prev_op,
                opacity=ghost_op,
                pinned=True,
            )
            self._last_ghost_hwnd = hwnd
            self._ensure_badge(hwnd)
            return True
        else:
            restore_op = info.pre_ghost_opacity or 100
            if not set_window_click_through(hwnd, False):
                return False
            set_window_opacity(hwnd, restore_op)
            self.state.update(hwnd, click_through=False, opacity=restore_op)
            self._remove_badge(hwnd)
            if self._last_ghost_hwnd == hwnd:
                self._last_ghost_hwnd = 0
            return True

    def _ensure_badge(self, hwnd: int) -> None:
        if hwnd not in self._badges:
            badge = GhostExitBadge(hwnd, lambda h: self.set_click_through(h, False))
            self._badges[hwnd] = badge
        self._badges[hwnd].sync_position()

    def _remove_badge(self, hwnd: int) -> None:
        badge = self._badges.pop(hwnd, None)
        if badge is not None:
            badge.hide()
            badge.deleteLater()

    def _sync_badges(self) -> None:
        for hwnd in list(self._badges.keys()):
            badge = self._badges[hwnd]
            if not badge.sync_position():
                self._remove_badge(hwnd)

    def reset_all(self) -> None:
        for info in list(self.state.click_through_windows()):
            self.set_click_through(info.hwnd, False)
        for hwnd in list(self._badges.keys()):
            self._remove_badge(hwnd)
        self._last_ghost_hwnd = 0
