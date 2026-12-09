"""Window Opacity control feature (15% - 100%)."""

from __future__ import annotations

from src.core.config import ConfigManager
from src.core.window_state import WindowStateManager
from src.win32_api.user32 import (
    get_foreground_window,
    get_window_opacity,
    is_manageable_window,
    is_valid_window,
    set_window_opacity,
)


class OpacityFeature:
    """Adjusts window opacity via SetLayeredWindowAttributes between 15% and 100%."""

    def __init__(self, state: WindowStateManager, config: ConfigManager) -> None:
        self.state = state
        self.config = config

    def set_opacity(self, hwnd: int, percent: int) -> int:
        if not is_valid_window(hwnd):
            return 100
        min_op = int(self.config.get("min_opacity", 15))
        clamped = max(min_op, min(100, int(percent)))
        if set_window_opacity(hwnd, clamped):
            self.state.update(hwnd, opacity=clamped)
            return clamped
        return get_window_opacity(hwnd)

    def step_active(self, delta: int) -> int:
        hwnd = get_foreground_window()
        if not is_manageable_window(hwnd):
            return 100
        current = self.get_opacity(hwnd)
        return self.set_opacity(hwnd, current + delta)

    def increase_active(self) -> int:
        step = int(self.config.get("opacity_step", 10))
        return self.step_active(step)

    def decrease_active(self) -> int:
        step = int(self.config.get("opacity_step", 10))
        return self.step_active(-step)

    def get_opacity(self, hwnd: int) -> int:
        info = self.state.get(hwnd)
        if info is not None:
            return info.opacity
        return get_window_opacity(hwnd)

    def reset_all(self) -> None:
        for info in list(self.state.all_managed()):
            if info.opacity != 100:
                set_window_opacity(info.hwnd, 100)
                self.state.update(info.hwnd, opacity=100)
