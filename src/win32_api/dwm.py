"""Safe native Win32 DWM API wrappers (dwmapi.dll).

Provides:
- DwmRegisterThumbnail / DwmUnregisterThumbnail / DwmUpdateThumbnailProperties / DwmQueryThumbnailSourceSize
  for hardware-accelerated 60fps Live PiP (Shrink Mode).
- DwmGetWindowAttribute(DWMWA_EXTENDED_FRAME_BOUNDS) for exact visible window bounds
  without Windows 10/11 invisible drop-shadow padding.
- DwmSetWindowAttribute for Windows 11 dark titlebar & rounded corners.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import logging
from typing import Optional, Tuple

from src.win32_api.user32 import get_window_rect

logger = logging.getLogger(__name__)

try:
    dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)
except Exception:
    dwmapi = None

# DWM Thumbnail Property Flags
DWM_TNP_RECTDESTINATION = 0x00000001
DWM_TNP_RECTSOURCE = 0x00000002
DWM_TNP_OPACITY = 0x00000004
DWM_TNP_VISIBLE = 0x00000008
DWM_TNP_SOURCECLIENTAREAONLY = 0x00000010

# DWM Window Attributes
DWMWA_EXTENDED_FRAME_BOUNDS = 9
DWMWA_CLOAKED = 14
DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_WINDOW_CORNER_PREFERENCE = 33

DWMWCP_ROUND = 2

HTHUMBNAIL = wt.HANDLE


class DWM_THUMBNAIL_PROPERTIES(ctypes.Structure):
    _fields_ = [
        ("dwFlags", wt.DWORD),
        ("rcDestination", wt.RECT),
        ("rcSource", wt.RECT),
        ("opacity", wt.BYTE),
        ("fVisible", wt.BOOL),
        ("fSourceClientAreaOnly", wt.BOOL),
    ]


class SIZE(ctypes.Structure):
    _fields_ = [
        ("cx", wt.LONG),
        ("cy", wt.LONG),
    ]


if dwmapi is not None:
    dwmapi.DwmRegisterThumbnail.argtypes = [wt.HWND, wt.HWND, ctypes.POINTER(HTHUMBNAIL)]
    dwmapi.DwmRegisterThumbnail.restype = ctypes.c_long

    dwmapi.DwmUnregisterThumbnail.argtypes = [HTHUMBNAIL]
    dwmapi.DwmUnregisterThumbnail.restype = ctypes.c_long

    dwmapi.DwmUpdateThumbnailProperties.argtypes = [HTHUMBNAIL, ctypes.POINTER(DWM_THUMBNAIL_PROPERTIES)]
    dwmapi.DwmUpdateThumbnailProperties.restype = ctypes.c_long

    dwmapi.DwmQueryThumbnailSourceSize.argtypes = [HTHUMBNAIL, ctypes.POINTER(SIZE)]
    dwmapi.DwmQueryThumbnailSourceSize.restype = ctypes.c_long

    dwmapi.DwmGetWindowAttribute.argtypes = [wt.HWND, wt.DWORD, ctypes.c_void_p, wt.DWORD]
    dwmapi.DwmGetWindowAttribute.restype = ctypes.c_long

    dwmapi.DwmSetWindowAttribute.argtypes = [wt.HWND, wt.DWORD, ctypes.c_void_p, wt.DWORD]
    dwmapi.DwmSetWindowAttribute.restype = ctypes.c_long


def register_thumbnail(dest_hwnd: int, src_hwnd: int) -> Optional[int]:
    """Register a live DWM thumbnail from src_hwnd into dest_hwnd."""
    if dwmapi is None:
        return None
    try:
        thumb = HTHUMBNAIL()
        hr = dwmapi.DwmRegisterThumbnail(dest_hwnd, src_hwnd, ctypes.byref(thumb))
        if hr == 0 and thumb.value:
            return int(thumb.value)
        logger.debug("DwmRegisterThumbnail failed hr=0x%X (dest=%s, src=%s)", hr & 0xFFFFFFFF, dest_hwnd, src_hwnd)
        return None
    except Exception as exc:
        logger.debug("register_thumbnail error: %s", exc)
        return None


def unregister_thumbnail(thumb_handle: int) -> bool:
    if dwmapi is None or not thumb_handle:
        return False
    try:
        hr = dwmapi.DwmUnregisterThumbnail(HTHUMBNAIL(thumb_handle))
        return hr == 0
    except Exception:
        return False


def query_thumbnail_source_size(thumb_handle: int) -> Tuple[int, int]:
    if dwmapi is None or not thumb_handle:
        return (0, 0)
    try:
        sz = SIZE()
        hr = dwmapi.DwmQueryThumbnailSourceSize(HTHUMBNAIL(thumb_handle), ctypes.byref(sz))
        if hr == 0:
            return (int(sz.cx), int(sz.cy))
    except Exception:
        pass
    return (0, 0)


def update_thumbnail_properties(
    thumb_handle: int,
    dest_rect: Tuple[int, int, int, int],
    opacity: int = 255,
    visible: bool = True,
    client_area_only: bool = False,
) -> bool:
    """Update live DWM thumbnail destination rectangle and visibility."""
    if dwmapi is None or not thumb_handle:
        return False
    try:
        props = DWM_THUMBNAIL_PROPERTIES()
        props.dwFlags = (
            DWM_TNP_RECTDESTINATION
            | DWM_TNP_OPACITY
            | DWM_TNP_VISIBLE
            | DWM_TNP_SOURCECLIENTAREAONLY
        )
        props.rcDestination = wt.RECT(
            int(dest_rect[0]), int(dest_rect[1]), int(dest_rect[2]), int(dest_rect[3])
        )
        props.opacity = max(0, min(255, int(opacity)))
        props.fVisible = bool(visible)
        props.fSourceClientAreaOnly = bool(client_area_only)
        hr = dwmapi.DwmUpdateThumbnailProperties(HTHUMBNAIL(thumb_handle), ctypes.byref(props))
        return hr == 0
    except Exception as exc:
        logger.debug("update_thumbnail_properties error: %s", exc)
        return False


def get_extended_frame_bounds(hwnd: int) -> Optional[Tuple[int, int, int, int]]:
    """Return exact visible (left, top, right, bottom) bounds without DWM shadow borders."""
    if dwmapi is not None:
        try:
            rect = wt.RECT()
            hr = dwmapi.DwmGetWindowAttribute(
                hwnd, DWMWA_EXTENDED_FRAME_BOUNDS, ctypes.byref(rect), ctypes.sizeof(rect)
            )
            if hr == 0 and (rect.right > rect.left) and (rect.bottom > rect.top):
                return (rect.left, rect.top, rect.right, rect.bottom)
        except Exception:
            pass
    return get_window_rect(hwnd)


def is_window_cloaked(hwnd: int) -> bool:
    """Return True if the window is cloaked by DWM (e.g. suspended UWP or other virtual desktop)."""
    if dwmapi is None:
        return False
    try:
        cloaked = wt.DWORD(0)
        hr = dwmapi.DwmGetWindowAttribute(
            hwnd, DWMWA_CLOAKED, ctypes.byref(cloaked), ctypes.sizeof(cloaked)
        )
        return hr == 0 and cloaked.value != 0
    except Exception:
        return False


def set_dark_titlebar(hwnd: int, enable: bool = True) -> bool:
    """Enable Windows 10/11 immersive dark titlebar on our own dialogs."""
    if dwmapi is None:
        return False
    try:
        val = ctypes.c_int(1 if enable else 0)
        hr = dwmapi.DwmSetWindowAttribute(
            hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE, ctypes.byref(val), ctypes.sizeof(val)
        )
        return hr == 0
    except Exception:
        return False


def set_rounded_corners(hwnd: int) -> bool:
    """Request Windows 11 native rounded corners for a window."""
    if dwmapi is None:
        return False
    try:
        val = ctypes.c_int(DWMWCP_ROUND)
        hr = dwmapi.DwmSetWindowAttribute(
            hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, ctypes.byref(val), ctypes.sizeof(val)
        )
        return hr == 0
    except Exception:
        return False
