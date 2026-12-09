"""Global hotkey manager using native Win32 RegisterHotKey + Qt nativeEventFilter."""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import logging
from typing import Callable, Dict, Tuple

from PySide6.QtCore import QAbstractNativeEventFilter

from src.win32_api.user32 import user32

logger = logging.getLogger(__name__)

WM_HOTKEY = 0x0312

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

# Virtual Key Codes
VK_UP = 0x26
VK_DOWN = 0x28
VK_LEFT = 0x25
VK_RIGHT = 0x27
VK_SPACE = 0x20
VK_NUMPAD1 = 0x61
VK_NUMPAD2 = 0x62
VK_NUMPAD3 = 0x63
VK_NUMPAD4 = 0x64
VK_NUMPAD5 = 0x65
VK_NUMPAD6 = 0x66
VK_NUMPAD7 = 0x67
VK_NUMPAD8 = 0x68
VK_NUMPAD9 = 0x69

user32.RegisterHotKey.argtypes = [wt.HWND, ctypes.c_int, wt.UINT, wt.UINT]
user32.RegisterHotKey.restype = wt.BOOL

user32.UnregisterHotKey.argtypes = [wt.HWND, ctypes.c_int]
user32.UnregisterHotKey.restype = wt.BOOL


class MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", wt.HWND),
        ("message", wt.UINT),
        ("wParam", wt.WPARAM),
        ("lParam", wt.LPARAM),
        ("time", wt.DWORD),
        ("pt", wt.POINT),
    ]


class HotkeyManager(QAbstractNativeEventFilter):
    """Registers system-wide Win32 hotkeys without low-level keyboard hooks."""

    def __init__(self) -> None:
        super().__init__()
        self._callbacks: Dict[int, Callable[[], None]] = {}
        self._next_id = 100

    def register(self, modifiers: int, vk: int, callback: Callable[[], None], name: str = "") -> int:
        hk_id = self._next_id
        self._next_id += 1
        try:
            ok = user32.RegisterHotKey(0, hk_id, modifiers | MOD_NOREPEAT, vk)
            if ok:
                self._callbacks[hk_id] = callback
                return hk_id
            logger.warning("Could not register hotkey '%s' (vk=0x%X, err=%s)", name, vk, ctypes.get_last_error())
        except Exception as exc:
            logger.warning("RegisterHotKey error for '%s': %s", name, exc)
        return -1

    def unregister_all(self) -> None:
        for hk_id in list(self._callbacks.keys()):
            try:
                user32.UnregisterHotKey(0, hk_id)
            except Exception:
                pass
        self._callbacks.clear()

    def nativeEventFilter(self, eventType, message) -> Tuple[bool, int]:
        try:
            if eventType in (b"windows_generic_MSG", b"windows_dispatcher_MSG"):
                msg = MSG.from_address(int(message))
                if msg.message == WM_HOTKEY:
                    hk_id = int(msg.wParam)
                    cb = self._callbacks.get(hk_id)
                    if cb is not None:
                        cb()
                        return True, 0
        except Exception as exc:
            logger.debug("Hotkey nativeEventFilter error: %s", exc)
        return False, 0
