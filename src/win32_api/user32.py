"""Safe native Win32 user32/kernel32 API wrappers via ctypes & pywin32.

All calls are wrapped in defensive try/except blocks so that elevated (UAC)
system windows, UWP cloaked windows, or suddenly closed HWNDs never crash the app.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import logging
import os
from typing import Callable, Optional, Tuple

logger = logging.getLogger(__name__)

# Load DLLs safely
user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
GWL_EXSTYLE = -20
GWL_STYLE = -16

WS_VISIBLE = 0x10000000
WS_MINIMIZE = 0x20000000
WS_MAXIMIZE = 0x01000000
WS_CHILD = 0x40000000
WS_POPUP = 0x80000000

WS_EX_TOPMOST = 0x00000008
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_LAYERED = 0x00080000
WS_EX_NOACTIVATE = 0x08000000

HWND_TOP = 0
HWND_BOTTOM = 1
HWND_TOPMOST = -1
HWND_NOTOPMOST = -2

SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_FRAMECHANGED = 0x0020
SWP_SHOWWINDOW = 0x0040
SWP_ASYNCWINDOWPOS = 0x4000

LWA_COLORKEY = 0x00000001
LWA_ALPHA = 0x00000002

SW_HIDE = 0
SW_SHOWNORMAL = 1
SW_SHOWMINIMIZED = 2
SW_SHOWMAXIMIZED = 3
SW_SHOWNOACTIVATE = 4
SW_SHOW = 5
SW_MINIMIZE = 6
SW_RESTORE = 9

GA_ROOT = 2

MONITOR_DEFAULTTONEAREST = 2

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79

# 64-bit / 32-bit pointer-safe GetWindowLongPtr / SetWindowLongPtr
LONG_PTR = ctypes.c_ssize_t

if hasattr(user32, "GetWindowLongPtrW"):
    _GetWindowLongPtr = user32.GetWindowLongPtrW
    _SetWindowLongPtr = user32.SetWindowLongPtrW
else:
    _GetWindowLongPtr = user32.GetWindowLongW
    _SetWindowLongPtr = user32.SetWindowLongW

_GetWindowLongPtr.argtypes = [wt.HWND, ctypes.c_int]
_GetWindowLongPtr.restype = LONG_PTR

_SetWindowLongPtr.argtypes = [wt.HWND, ctypes.c_int, LONG_PTR]
_SetWindowLongPtr.restype = LONG_PTR

user32.SetWindowPos.argtypes = [
    wt.HWND,
    wt.HWND,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wt.UINT,
]
user32.SetWindowPos.restype = wt.BOOL

user32.SetLayeredWindowAttributes.argtypes = [wt.HWND, wt.COLORREF, wt.BYTE, wt.DWORD]
user32.SetLayeredWindowAttributes.restype = wt.BOOL

user32.GetLayeredWindowAttributes.argtypes = [
    wt.HWND,
    ctypes.POINTER(wt.COLORREF),
    ctypes.POINTER(wt.BYTE),
    ctypes.POINTER(wt.DWORD),
]
user32.GetLayeredWindowAttributes.restype = wt.BOOL

user32.IsWindow.argtypes = [wt.HWND]
user32.IsWindow.restype = wt.BOOL

user32.IsWindowVisible.argtypes = [wt.HWND]
user32.IsWindowVisible.restype = wt.BOOL

user32.IsIconic.argtypes = [wt.HWND]
user32.IsIconic.restype = wt.BOOL

user32.IsZoomed.argtypes = [wt.HWND]
user32.IsZoomed.restype = wt.BOOL

user32.GetForegroundWindow.argtypes = []
user32.GetForegroundWindow.restype = wt.HWND

user32.SetForegroundWindow.argtypes = [wt.HWND]
user32.SetForegroundWindow.restype = wt.BOOL

user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
user32.ShowWindow.restype = wt.BOOL

user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
user32.GetWindowRect.restype = wt.BOOL

user32.GetCursorPos.argtypes = [ctypes.POINTER(wt.POINT)]
user32.GetCursorPos.restype = wt.BOOL

user32.WindowFromPoint.argtypes = [wt.POINT]
user32.WindowFromPoint.restype = wt.HWND

user32.GetAncestor.argtypes = [wt.HWND, wt.UINT]
user32.GetAncestor.restype = wt.HWND

user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowThreadProcessId.restype = wt.DWORD

user32.GetWindowTextLengthW.argtypes = [wt.HWND]
user32.GetWindowTextLengthW.restype = ctypes.c_int

user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.restype = ctypes.c_int

user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetClassNameW.restype = ctypes.c_int

user32.MonitorFromWindow.argtypes = [wt.HWND, wt.DWORD]
user32.MonitorFromWindow.restype = wt.HMONITOR

kernel32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
kernel32.OpenProcess.restype = wt.HANDLE

kernel32.CloseHandle.argtypes = [wt.HANDLE]
kernel32.CloseHandle.restype = wt.BOOL

kernel32.QueryFullProcessImageNameW.argtypes = [
    wt.HANDLE,
    wt.DWORD,
    wt.LPWSTR,
    ctypes.POINTER(wt.DWORD),
]
kernel32.QueryFullProcessImageNameW.restype = wt.BOOL


class MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wt.DWORD),
        ("rcMonitor", wt.RECT),
        ("rcWork", wt.RECT),
        ("dwFlags", wt.DWORD),
    ]


user32.GetMonitorInfoW.argtypes = [wt.HMONITOR, ctypes.POINTER(MONITORINFO)]
user32.GetMonitorInfoW.restype = wt.BOOL

# System shell classes we should never manipulate
IGNORED_WINDOW_CLASSES = frozenset({
    "Shell_TrayWnd",
    "Shell_SecondaryTrayWnd",
    "Progman",
    "WorkerW",
    "Windows.UI.Core.CoreWindow",
    "NotifyIconOverflowWindow",
    "TopLevelWindowForOverflowXamlIsland",
    "MultitaskingViewFrame",
    "ForegroundStaging",
    "TaskListThumbnailWnd",
    "EdgeUiInputTopWndClass",
    "WinFluxMagnifierHost",
})

OWN_PID = os.getpid()


# ---------------------------------------------------------------------------
# Safe Wrapper Functions
# ---------------------------------------------------------------------------

def is_valid_window(hwnd: int) -> bool:
    """Return True if hwnd is an existing window handle."""
    try:
        return bool(hwnd and user32.IsWindow(hwnd))
    except Exception:
        return False


def is_window_visible(hwnd: int) -> bool:
    try:
        return bool(hwnd and user32.IsWindowVisible(hwnd))
    except Exception:
        return False


def is_window_minimized(hwnd: int) -> bool:
    try:
        return bool(hwnd and user32.IsIconic(hwnd))
    except Exception:
        return False


def is_window_maximized(hwnd: int) -> bool:
    try:
        return bool(hwnd and user32.IsZoomed(hwnd))
    except Exception:
        return False


def get_foreground_window() -> int:
    try:
        return int(user32.GetForegroundWindow() or 0)
    except Exception:
        return 0


def get_window_pid(hwnd: int) -> int:
    try:
        pid = wt.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return int(pid.value)
    except Exception:
        return 0


def get_window_title(hwnd: int) -> str:
    try:
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return ""
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        return buf.value
    except Exception:
        return ""


def get_window_class(hwnd: int) -> str:
    try:
        buf = ctypes.create_unicode_buffer(256)
        user32.GetClassNameW(hwnd, buf, 256)
        return buf.value
    except Exception:
        return ""


def get_window_exe_name(hwnd: int) -> str:
    """Return lowercase executable filename (e.g. 'vlc.exe') for hwnd, or ''."""
    try:
        pid = get_window_pid(hwnd)
        if not pid:
            return ""
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return ""
        try:
            size = wt.DWORD(1024)
            buf = ctypes.create_unicode_buffer(1024)
            if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                return os.path.basename(buf.value).lower()
            return ""
        finally:
            kernel32.CloseHandle(handle)
    except Exception:
        return ""


def is_manageable_window(hwnd: int) -> bool:
    """Check whether hwnd is a normal, manageable user window (not our own UI or shell)."""
    try:
        if not hwnd or not is_valid_window(hwnd):
            return False
        if get_window_pid(hwnd) == OWN_PID:
            return False
        cls = get_window_class(hwnd)
        if cls in IGNORED_WINDOW_CLASSES:
            return False
        if not is_window_visible(hwnd):
            return False
        style = _GetWindowLongPtr(hwnd, GWL_STYLE)
        if style & WS_CHILD:
            return False
        return True
    except Exception:
        return False


def get_ex_style(hwnd: int) -> int:
    try:
        return int(_GetWindowLongPtr(hwnd, GWL_EXSTYLE))
    except Exception:
        return 0


def set_ex_style(hwnd: int, ex_style: int) -> bool:
    try:
        ctypes.set_last_error(0)
        res = _SetWindowLongPtr(hwnd, GWL_EXSTYLE, ex_style)
        if res == 0 and ctypes.get_last_error() != 0:
            return False
        return True
    except Exception as exc:
        logger.debug("set_ex_style failed for %s: %s", hwnd, exc)
        return False


def is_window_topmost(hwnd: int) -> bool:
    return bool(get_ex_style(hwnd) & WS_EX_TOPMOST)


def set_window_topmost(hwnd: int, topmost: bool) -> bool:
    """Pin or unpin a window using SetWindowPos(HWND_TOPMOST / HWND_NOTOPMOST)."""
    try:
        if not is_valid_window(hwnd):
            return False
        insert_after = HWND_TOPMOST if topmost else HWND_NOTOPMOST
        flags = SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE
        ok = bool(user32.SetWindowPos(hwnd, insert_after, 0, 0, 0, 0, flags))
        if not ok:
            logger.debug("SetWindowPos topmost=%s failed for %s (err=%s)", topmost, hwnd, ctypes.get_last_error())
        return ok
    except Exception as exc:
        logger.debug("set_window_topmost error for %s: %s", hwnd, exc)
        return False


def set_window_opacity(hwnd: int, percent: int) -> bool:
    """Set window opacity between 15 and 100 percent via SetLayeredWindowAttributes."""
    try:
        if not is_valid_window(hwnd):
            return False
        clamped = max(1, min(100, int(percent)))
        alpha = int(round(clamped * 255 / 100))
        ex = get_ex_style(hwnd)
        if not (ex & WS_EX_LAYERED):
            if not set_ex_style(hwnd, ex | WS_EX_LAYERED):
                return False
        ok = bool(user32.SetLayeredWindowAttributes(hwnd, 0, alpha, LWA_ALPHA))
        return ok
    except Exception as exc:
        logger.debug("set_window_opacity error for %s: %s", hwnd, exc)
        return False


def get_window_opacity(hwnd: int) -> int:
    """Return current opacity percentage (1-100), defaulting to 100."""
    try:
        ex = get_ex_style(hwnd)
        if not (ex & WS_EX_LAYERED):
            return 100
        cr_key = wt.COLORREF(0)
        alpha = wt.BYTE(255)
        flags = wt.DWORD(0)
        if user32.GetLayeredWindowAttributes(hwnd, ctypes.byref(cr_key), ctypes.byref(alpha), ctypes.byref(flags)):
            if flags.value & LWA_ALPHA:
                return max(1, min(100, int(round(alpha.value * 100 / 255))))
        return 100
    except Exception:
        return 100


def set_window_click_through(hwnd: int, enable: bool, ghost_opacity: int = 55) -> bool:
    """Enable or disable WS_EX_TRANSPARENT click-through (Ghost Mode)."""
    try:
        if not is_valid_window(hwnd):
            return False
        ex = get_ex_style(hwnd)
        if enable:
            new_ex = ex | WS_EX_LAYERED | WS_EX_TRANSPARENT
            if not set_ex_style(hwnd, new_ex):
                return False
            set_window_opacity(hwnd, ghost_opacity)
        else:
            new_ex = ex & ~WS_EX_TRANSPARENT
            if not set_ex_style(hwnd, new_ex):
                return False
        user32.SetWindowPos(
            hwnd, 0, 0, 0, 0, 0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED,
        )
        return True
    except Exception as exc:
        logger.debug("set_window_click_through error for %s: %s", hwnd, exc)
        return False


def is_window_click_through(hwnd: int) -> bool:
    return bool(get_ex_style(hwnd) & WS_EX_TRANSPARENT)


def get_window_rect(hwnd: int) -> Optional[Tuple[int, int, int, int]]:
    """Return (left, top, right, bottom) screen coordinates of hwnd."""
    try:
        rect = wt.RECT()
        if user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return (rect.left, rect.top, rect.right, rect.bottom)
        return None
    except Exception:
        return None


def set_window_pos_rect(
    hwnd: int,
    x: int,
    y: int,
    width: int,
    height: int,
    insert_after: int = HWND_TOP,
    no_zorder: bool = True,
    no_activate: bool = False,
) -> bool:
    try:
        if not is_valid_window(hwnd):
            return False
        if is_window_maximized(hwnd) or is_window_minimized(hwnd):
            user32.ShowWindow(hwnd, SW_RESTORE)
        flags = 0
        if no_zorder:
            flags |= SWP_NOZORDER
        if no_activate:
            flags |= SWP_NOACTIVATE
        return bool(user32.SetWindowPos(hwnd, insert_after, int(x), int(y), int(width), int(height), flags))
    except Exception as exc:
        logger.debug("set_window_pos_rect error for %s: %s", hwnd, exc)
        return False


def bring_to_front(hwnd: int) -> bool:
    try:
        if not is_valid_window(hwnd):
            return False
        if is_window_minimized(hwnd):
            user32.ShowWindow(hwnd, SW_RESTORE)
        user32.SetForegroundWindow(hwnd)
        return True
    except Exception:
        return False


def send_to_bottom(hwnd: int) -> bool:
    try:
        if not is_valid_window(hwnd):
            return False
        return bool(user32.SetWindowPos(hwnd, HWND_BOTTOM, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE))
    except Exception:
        return False


def get_cursor_pos() -> Tuple[int, int]:
    try:
        pt = wt.POINT()
        if user32.GetCursorPos(ctypes.byref(pt)):
            return (pt.x, pt.y)
    except Exception:
        pass
    return (0, 0)


def get_root_window_at_point(x: int, y: int) -> int:
    """Return the top-level root window HWND at screen coordinate (x, y)."""
    try:
        pt = wt.POINT(int(x), int(y))
        hwnd = user32.WindowFromPoint(pt)
        if not hwnd:
            return 0
        root = user32.GetAncestor(hwnd, GA_ROOT)
        return int(root or hwnd)
    except Exception:
        return 0


def get_monitor_work_area(hwnd: int) -> Tuple[int, int, int, int]:
    """Return (left, top, right, bottom) work area of the monitor hosting hwnd."""
    try:
        hmon = user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST)
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        if hmon and user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            r = mi.rcWork
            return (r.left, r.top, r.right, r.bottom)
    except Exception:
        pass
    return (0, 0, 1920, 1040)


def get_virtual_screen_rect() -> Tuple[int, int, int, int]:
    """Return (x, y, width, height) of the entire virtual desktop across all monitors."""
    try:
        x = user32.GetSystemMetrics(SM_XVIRTUALSCREEN)
        y = user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
        w = user32.GetSystemMetrics(SM_CXVIRTUALSCREEN)
        h = user32.GetSystemMetrics(SM_CYVIRTUALSCREEN)
        return (x, y, w, h)
    except Exception:
        return (0, 0, 1920, 1080)


def enum_visible_windows() -> list[int]:
    """Enumerate all visible top-level manageable windows."""
    result: list[int] = []
    try:
        WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

        def _callback(hwnd: int, _lparam: int) -> bool:
            if is_manageable_window(hwnd):
                title = get_window_title(hwnd)
                if title:
                    result.append(int(hwnd))
            return True

        cb = WNDENUMPROC(_callback)
        user32.EnumWindows(cb, 0)
    except Exception as exc:
        logger.debug("enum_visible_windows error: %s", exc)
    return result


def make_window_no_activate(hwnd: int) -> bool:
    """Ensure a Qt overlay/toolbar window never steals focus when clicked."""
    ex = get_ex_style(hwnd)
    return set_ex_style(hwnd, ex | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW)


def make_window_click_through_overlay(hwnd: int) -> bool:
    """Make an overlay window completely click-through and non-activating."""
    ex = get_ex_style(hwnd)
    return set_ex_style(hwnd, ex | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW)
