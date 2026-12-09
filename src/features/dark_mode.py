"""Force Dark Mode / Smart Color Invert feature via Windows Magnification API.

Smart Auto-Detection prevents already-dark interfaces (VS Code, Discord, dark
browser tabs, etc.) from being inverted into bright/light colors.
"""

from __future__ import annotations

import logging
import time
from typing import Callable, Dict, List, Optional

from PySide6.QtCore import QObject, QTimer

from src.core.config import ConfigManager
from src.core.window_state import WindowStateManager
from src.win32_api.dwm import get_extended_frame_bounds, is_window_cloaked
from src.win32_api.magnification import (
    CLASSIC_INVERT_MATRIX,
    DIM_NIGHT_MATRIX,
    SMART_DARK_MATRIX,
    MagnifierOverlay,
    is_window_already_dark,
    mag_uninitialize,
)
from src.win32_api.user32 import (
    get_foreground_window,
    get_window_title,
    is_manageable_window,
    is_valid_window,
    is_window_minimized,
    is_window_visible,
)

logger = logging.getLogger(__name__)

# Re-check underlying window luminance every 650ms in smart mode (e.g., switching tabs)
DYNAMIC_BRIGHTNESS_CHECK_INTERVAL = 0.65


class DarkModeFeature(QObject):
    """Applies per-window Smart Dark Mode using magnification.dll (MagSetColorEffect)."""

    def __init__(
        self,
        state: WindowStateManager,
        config: ConfigManager,
        get_excluded_hwnds: Callable[[], List[int]] | None = None,
        on_already_dark: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__()
        self.state = state
        self.config = config
        self._get_excluded_hwnds = get_excluded_hwnds
        self._on_already_dark = on_already_dark
        self._overlays: Dict[int, MagnifierOverlay] = {}
        self._paused_as_dark: Dict[int, bool] = {}
        self._last_brightness_check: Dict[int, float] = {}

        # Active only when at least one window has dark mode enabled
        self._sync_timer = QTimer(self)
        self._sync_timer.setInterval(33)  # ~30fps position/source sync
        self._sync_timer.timeout.connect(self._sync_overlays)

    def _current_style(self) -> str:
        return str(self.config.get("dark_mode_style", "smart"))

    def _current_matrix(self):
        style = self._current_style()
        if style == "invert":
            return CLASSIC_INVERT_MATRIX
        if style == "dim":
            return DIM_NIGHT_MATRIX
        return SMART_DARK_MATRIX

    def toggle_active(self) -> bool:
        hwnd = get_foreground_window()
        if not is_manageable_window(hwnd):
            return False
        return self.toggle(hwnd)

    def toggle(self, hwnd: int) -> bool:
        if hwnd in self._overlays:
            return self.set_dark_mode(hwnd, False)
        return self.set_dark_mode(hwnd, True)

    def set_dark_mode(self, hwnd: int, enable: bool) -> bool:
        if not is_valid_window(hwnd):
            return False

        if enable:
            if hwnd in self._overlays:
                return True
            rect = get_extended_frame_bounds(hwnd)
            if not rect:
                return False

            # In Smart mode, check if the window ALREADY has a dark background before inverting
            if self._current_style() == "smart":
                already_dark = is_window_already_dark(hwnd, rect, use_print_window=True)
                if already_dark is None:
                    already_dark = is_window_already_dark(hwnd, rect, use_print_window=False)
                if already_dark is True:
                    title = get_window_title(hwnd) or "Aktif pencere"
                    logger.info("Skipping dark invert for already-dark window: %s", title)
                    if self._on_already_dark is not None:
                        self._on_already_dark(title)
                    return False

            overlay = MagnifierOverlay(hwnd, matrix=self._current_matrix())
            if not overlay.create(rect):
                return False
            self._overlays[hwnd] = overlay
            self._paused_as_dark[hwnd] = False
            self._last_brightness_check[hwnd] = time.monotonic()
            self._update_exclusions(overlay)
            self.state.update(hwnd, dark_mode=True)
            if not self._sync_timer.isActive():
                self._sync_timer.start()
            return True
        else:
            overlay = self._overlays.pop(hwnd, None)
            self._paused_as_dark.pop(hwnd, None)
            self._last_brightness_check.pop(hwnd, None)
            if overlay is not None:
                overlay.destroy()
            self.state.update(hwnd, dark_mode=False)
            if not self._overlays and self._sync_timer.isActive():
                self._sync_timer.stop()
            return True

    def refresh_style(self) -> None:
        matrix = self._current_matrix()
        style = self._current_style()
        for hwnd, overlay in self._overlays.items():
            overlay.set_color_matrix(matrix)
            if style != "smart":
                self._paused_as_dark[hwnd] = False

    def _update_exclusions(self, overlay: MagnifierOverlay) -> None:
        excluded = [overlay.host_hwnd]
        for other in self._overlays.values():
            if other.host_hwnd and other.host_hwnd != overlay.host_hwnd:
                excluded.append(other.host_hwnd)
        if self._get_excluded_hwnds is not None:
            for h in self._get_excluded_hwnds():
                if h:
                    excluded.append(h)
        overlay.set_excluded_hwnds(excluded)

    def _sync_overlays(self) -> None:
        if not self._overlays:
            self._sync_timer.stop()
            return

        fg = get_foreground_window()
        now = time.monotonic()
        is_smart = self._current_style() == "smart"

        for hwnd in list(self._overlays.keys()):
            overlay = self._overlays[hwnd]
            if not is_valid_window(hwnd):
                overlay.destroy()
                self._overlays.pop(hwnd, None)
                self._paused_as_dark.pop(hwnd, None)
                self._last_brightness_check.pop(hwnd, None)
                self.state.update(hwnd, dark_mode=False)
                continue

            if not is_window_visible(hwnd) or is_window_minimized(hwnd) or is_window_cloaked(hwnd):
                overlay.hide()
                continue

            # Only show magnifier overlay when target window is active or pinned
            info = self.state.get(hwnd)
            is_pinned = bool(info and info.pinned)
            if hwnd != fg and not is_pinned:
                overlay.hide()
                continue

            rect = get_extended_frame_bounds(hwnd)
            if not rect:
                overlay.hide()
                continue

            # Dynamically pause inversion if underlying content switched to a dark page/tab
            if is_smart:
                last_check = self._last_brightness_check.get(hwnd, 0.0)
                if now - last_check >= DYNAMIC_BRIGHTNESS_CHECK_INTERVAL:
                    self._last_brightness_check[hwnd] = now
                    # When paused, screen capture is accurate; when active, PrintWindow reads raw window
                    use_pw = not self._paused_as_dark.get(hwnd, False)
                    dark_now: Optional[bool] = is_window_already_dark(hwnd, rect, use_print_window=use_pw)
                    if dark_now is not None:
                        self._paused_as_dark[hwnd] = dark_now

                if self._paused_as_dark.get(hwnd, False):
                    overlay.hide()
                    continue

            self._update_exclusions(overlay)
            overlay.update_rect(rect, show=True)

    def reset_all(self) -> None:
        self._sync_timer.stop()
        for hwnd in list(self._overlays.keys()):
            overlay = self._overlays.pop(hwnd, None)
            if overlay is not None:
                overlay.destroy()
            self.state.update(hwnd, dark_mode=False)
        self._paused_as_dark.clear()
        self._last_brightness_check.clear()

    def shutdown(self) -> None:
        self.reset_all()
        mag_uninitialize()
