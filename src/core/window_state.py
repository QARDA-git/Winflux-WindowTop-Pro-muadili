"""Centralized state tracker for all windows managed by WinFlux."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List

from PySide6.QtCore import QObject, Signal

from src.win32_api.user32 import get_window_exe_name, get_window_title, is_valid_window


@dataclass
class ManagedWindowInfo:
    hwnd: int
    title: str = ""
    exe: str = ""
    pinned: bool = False
    opacity: int = 100
    pre_ghost_opacity: int = 100
    click_through: bool = False
    dark_mode: bool = False
    shrunk: bool = False

    def is_modified(self) -> bool:
        return (
            self.pinned
            or self.opacity != 100
            or self.click_through
            or self.dark_mode
            or self.shrunk
        )


class WindowStateManager(QObject):
    """Stores per-HWND state and notifies UI components on changes."""

    state_changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._windows: Dict[int, ManagedWindowInfo] = {}

    def get_or_create(self, hwnd: int) -> ManagedWindowInfo:
        info = self._windows.get(hwnd)
        if info is None:
            info = ManagedWindowInfo(
                hwnd=hwnd,
                title=get_window_title(hwnd) or f"Window {hwnd}",
                exe=get_window_exe_name(hwnd),
            )
            self._windows[hwnd] = info
        else:
            title = get_window_title(hwnd)
            if title:
                info.title = title
        return info

    def get(self, hwnd: int) -> ManagedWindowInfo | None:
        return self._windows.get(hwnd)

    def update(self, hwnd: int, **kwargs) -> ManagedWindowInfo:
        info = self.get_or_create(hwnd)
        for k, v in kwargs.items():
            if hasattr(info, k):
                setattr(info, k, v)
        if not info.is_modified():
            self._windows.pop(hwnd, None)
        self.state_changed.emit()
        return info

    def prune_dead_windows(self) -> List[int]:
        """Remove entries for windows that no longer exist. Returns removed HWNDs."""
        dead = [hwnd for hwnd in list(self._windows.keys()) if not is_valid_window(hwnd)]
        for hwnd in dead:
            self._windows.pop(hwnd, None)
        if dead:
            self.state_changed.emit()
        return dead

    def all_managed(self) -> List[ManagedWindowInfo]:
        self.prune_dead_windows()
        return list(self._windows.values())

    def pinned_windows(self) -> List[ManagedWindowInfo]:
        return [w for w in self.all_managed() if w.pinned]

    def click_through_windows(self) -> List[ManagedWindowInfo]:
        return [w for w in self.all_managed() if w.click_through]

    def dark_mode_windows(self) -> List[ManagedWindowInfo]:
        return [w for w in self.all_managed() if w.dark_mode]

    def shrunk_windows(self) -> List[ManagedWindowInfo]:
        return [w for w in self.all_managed() if w.shrunk]

    def clear(self) -> None:
        self._windows.clear()
        self.state_changed.emit()
