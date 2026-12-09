"""Safe native Win32 Magnification API wrapper (magnification.dll).

Uses the per-window `Magnifier` child control hosted in a click-through,
layered top-level Win32 window to apply real-time hardware-accelerated
Smart Dark Mode (hue-preserving luminance inversion) to individual windows.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import logging
from typing import Optional, Sequence, Tuple

from src.win32_api.user32 import (
    HWND_TOPMOST,
    LWA_ALPHA,
    SW_HIDE,
    SW_SHOWNOACTIVATE,
    SWP_NOACTIVATE,
    SWP_SHOWWINDOW,
    WS_CHILD,
    WS_EX_LAYERED,
    WS_EX_NOACTIVATE,
    WS_EX_TOOLWINDOW,
    WS_EX_TOPMOST,
    WS_EX_TRANSPARENT,
    WS_POPUP,
    WS_VISIBLE,
    kernel32,
    user32,
)

logger = logging.getLogger(__name__)

try:
    magnification = ctypes.WinDLL("magnification", use_last_error=True)
except Exception:
    magnification = None

MW_FILTERMODE_EXCLUDE = 0
MW_FILTERMODE_INCLUDE = 1
WC_MAGNIFIER = "Magnifier"
HOST_CLASS_NAME = "WinFluxMagnifierHost"


class MAGCOLOREFFECT(ctypes.Structure):
    _fields_ = [("transform", (ctypes.c_float * 5) * 5)]


class MAGTRANSFORM(ctypes.Structure):
    _fields_ = [("v", (ctypes.c_float * 3) * 3)]


# Smart Dark Mode (Hue-Preserving Luminance Invert) 5x5 matrix:
# Maps White (1,1,1) -> Deep Dark Gray (~#101010)
# Maps Black (0,0,0) -> Soft Off-White (~#F0F0F0)
# Preserves hues (red stays red, blue stays blue, green stays green).
SMART_DARK_MATRIX: Tuple[Tuple[float, ...], ...] = (
    ( 0.293, -0.587, -0.587, 0.0, 0.0),
    (-0.587,  0.293, -0.587, 0.0, 0.0),
    (-0.587, -0.587,  0.293, 0.0, 0.0),
    ( 0.0,    0.0,    0.0,   1.0, 0.0),
    ( 0.94,   0.94,   0.94,  0.0, 1.0),
)

# Classic full RGB invert matrix
CLASSIC_INVERT_MATRIX: Tuple[Tuple[float, ...], ...] = (
    (-1.0,  0.0,  0.0, 0.0, 0.0),
    ( 0.0, -1.0,  0.0, 0.0, 0.0),
    ( 0.0,  0.0, -1.0, 0.0, 0.0),
    ( 0.0,  0.0,  0.0, 1.0, 0.0),
    ( 1.0,  1.0,  1.0, 0.0, 1.0),
)

# Non-inverting Night Dim / Glare Reduction matrix (never turns dark pixels light)
DIM_NIGHT_MATRIX: Tuple[Tuple[float, ...], ...] = (
    ( 0.72, 0.0,  0.0,  0.0, 0.0),
    ( 0.0,  0.72, 0.0,  0.0, 0.0),
    ( 0.0,  0.0,  0.68, 0.0, 0.0),
    ( 0.0,  0.0,  0.0,  1.0, 0.0),
    ( 0.0,  0.0,  0.0,  0.0, 1.0),
)


# ---------------------------------------------------------------------------
# Fast GDI Window Brightness / Dark-Theme Detector (zero external deps)
# ---------------------------------------------------------------------------
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)

SRCCOPY = 0x00CC0020
HALFTONE = 4
DIB_RGB_COLORS = 0
PW_RENDERFULLCONTENT = 0x00000002


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wt.DWORD),
        ("biWidth", wt.LONG),
        ("biHeight", wt.LONG),
        ("biPlanes", wt.WORD),
        ("biBitCount", wt.WORD),
        ("biCompression", wt.DWORD),
        ("biSizeImage", wt.DWORD),
        ("biXPelsPerMeter", wt.LONG),
        ("biYPelsPerMeter", wt.LONG),
        ("biClrUsed", wt.DWORD),
        ("biClrImportant", wt.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [
        ("bmiHeader", BITMAPINFOHEADER),
        ("bmiColors", wt.DWORD * 3),
    ]


user32.GetDC.argtypes = [wt.HWND]
user32.GetDC.restype = wt.HDC

user32.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
user32.ReleaseDC.restype = ctypes.c_int

user32.PrintWindow.argtypes = [wt.HWND, wt.HDC, wt.UINT]
user32.PrintWindow.restype = wt.BOOL

gdi32.CreateCompatibleDC.argtypes = [wt.HDC]
gdi32.CreateCompatibleDC.restype = wt.HDC

gdi32.DeleteDC.argtypes = [wt.HDC]
gdi32.DeleteDC.restype = wt.BOOL

gdi32.CreateCompatibleBitmap.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int]
gdi32.CreateCompatibleBitmap.restype = wt.HBITMAP

gdi32.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]
gdi32.SelectObject.restype = wt.HGDIOBJ

gdi32.DeleteObject.argtypes = [wt.HGDIOBJ]
gdi32.DeleteObject.restype = wt.BOOL

gdi32.SetStretchBltMode.argtypes = [wt.HDC, ctypes.c_int]
gdi32.SetStretchBltMode.restype = ctypes.c_int

gdi32.StretchBlt.argtypes = [
    wt.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wt.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wt.DWORD,
]
gdi32.StretchBlt.restype = wt.BOOL

gdi32.GetDIBits.argtypes = [
    wt.HDC, wt.HBITMAP, wt.UINT, wt.UINT, ctypes.c_void_p,
    ctypes.POINTER(BITMAPINFO), wt.UINT,
]
gdi32.GetDIBits.restype = ctypes.c_int


def analyze_window_brightness(
    hwnd: int,
    rect: Tuple[int, int, int, int],
    use_print_window: bool = False,
) -> Optional[Tuple[float, float]]:
    """Sample a window's interior into a 32x32 GDI bitmap and return (avg_luminance, dark_ratio).

    Returns None if capture fails or is inconclusive (e.g. DRM/all-zero PrintWindow).
    - avg_luminance: 0.0 (pure black) to 255.0 (pure white)
    - dark_ratio: 0.0 to 1.0 fraction of interior pixels with luminance < 110
    """
    left, top, right, bottom = rect
    w = right - left
    h = bottom - top
    if w < 40 or h < 40:
        return None

    sample_n = 32
    screen_dc = 0
    src_dc = 0
    src_bmp = 0
    small_dc = 0
    small_bmp = 0
    old_src = 0
    old_small = 0

    try:
        screen_dc = user32.GetDC(0)
        if not screen_dc:
            return None

        small_dc = gdi32.CreateCompatibleDC(screen_dc)
        small_bmp = gdi32.CreateCompatibleBitmap(screen_dc, sample_n, sample_n)
        if not small_dc or not small_bmp:
            return None
        old_small = gdi32.SelectObject(small_dc, small_bmp)
        gdi32.SetStretchBltMode(small_dc, HALFTONE)

        if use_print_window:
            # Capture the underlying window content directly (excludes topmost Magnifier overlay)
            src_dc = gdi32.CreateCompatibleDC(screen_dc)
            src_bmp = gdi32.CreateCompatibleBitmap(screen_dc, w, h)
            if not src_dc or not src_bmp:
                return None
            old_src = gdi32.SelectObject(src_dc, src_bmp)
            if not user32.PrintWindow(hwnd, src_dc, PW_RENDERFULLCONTENT):
                return None
            gdi32.StretchBlt(small_dc, 0, 0, sample_n, sample_n, src_dc, 0, 0, w, h, SRCCOPY)
        else:
            # Direct screen capture (fast & works for 100% of GPU/DirectX/Chromium windows)
            gdi32.StretchBlt(small_dc, 0, 0, sample_n, sample_n, screen_dc, left, top, w, h, SRCCOPY)

        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = sample_n
        bmi.bmiHeader.biHeight = -sample_n  # top-down
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = 0  # BI_RGB

        buf = (ctypes.c_ubyte * (sample_n * sample_n * 4))()
        lines = gdi32.GetDIBits(small_dc, small_bmp, 0, sample_n, buf, ctypes.byref(bmi), DIB_RGB_COLORS)
        if lines != sample_n:
            return None

        # Sample interior region (skip outer 15% border/titlebar)
        margin = 5
        total_lum = 0.0
        dark_count = 0
        max_val = 0
        count = 0

        for y in range(margin, sample_n - margin):
            row_off = y * sample_n * 4
            for x in range(margin, sample_n - margin):
                idx = row_off + x * 4
                b = buf[idx]
                g = buf[idx + 1]
                r = buf[idx + 2]
                if r > max_val:
                    max_val = r
                if g > max_val:
                    max_val = g
                if b > max_val:
                    max_val = b
                lum = 0.299 * r + 0.587 * g + 0.114 * b
                total_lum += lum
                if lum < 110.0:
                    dark_count += 1
                count += 1

        if count == 0:
            return None
        # If PrintWindow returned an all-zero buffer, treat as inconclusive
        if use_print_window and max_val == 0:
            return None

        return (total_lum / count, dark_count / count)
    except Exception as exc:
        logger.debug("analyze_window_brightness error: %s", exc)
        return None
    finally:
        if src_dc and old_src:
            gdi32.SelectObject(src_dc, old_src)
        if small_dc and old_small:
            gdi32.SelectObject(small_dc, old_small)
        if src_bmp:
            gdi32.DeleteObject(src_bmp)
        if src_dc:
            gdi32.DeleteDC(src_dc)
        if small_bmp:
            gdi32.DeleteObject(small_bmp)
        if small_dc:
            gdi32.DeleteDC(small_dc)
        if screen_dc:
            user32.ReleaseDC(0, screen_dc)


def is_window_already_dark(
    hwnd: int,
    rect: Tuple[int, int, int, int],
    use_print_window: bool = False,
) -> Optional[bool]:
    """Return True if window already has a dark theme, False if light, None if unknown."""
    res = analyze_window_brightness(hwnd, rect, use_print_window=use_print_window)
    if res is None:
        return None
    avg_lum, dark_ratio = res
    return avg_lum < 115.0 or dark_ratio >= 0.55

if magnification is not None:
    magnification.MagInitialize.argtypes = []
    magnification.MagInitialize.restype = wt.BOOL

    magnification.MagUninitialize.argtypes = []
    magnification.MagUninitialize.restype = wt.BOOL

    magnification.MagSetWindowSource.argtypes = [wt.HWND, wt.RECT]
    magnification.MagSetWindowSource.restype = wt.BOOL

    magnification.MagSetWindowTransform.argtypes = [wt.HWND, ctypes.POINTER(MAGTRANSFORM)]
    magnification.MagSetWindowTransform.restype = wt.BOOL

    magnification.MagSetColorEffect.argtypes = [wt.HWND, ctypes.POINTER(MAGCOLOREFFECT)]
    magnification.MagSetColorEffect.restype = wt.BOOL

    magnification.MagSetWindowFilterList.argtypes = [
        wt.HWND,
        wt.DWORD,
        ctypes.c_int,
        ctypes.POINTER(wt.HWND),
    ]
    magnification.MagSetWindowFilterList.restype = wt.BOOL


# Win32 window creation structures for native magnifier host
WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wt.UINT),
        ("style", wt.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wt.HINSTANCE),
        ("hIcon", wt.HICON),
        ("hCursor", wt.HANDLE),
        ("hbrBackground", wt.HBRUSH),
        ("lpszMenuName", wt.LPCWSTR),
        ("lpszClassName", wt.LPCWSTR),
        ("hIconSm", wt.HICON),
    ]


user32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.DefWindowProcW.restype = ctypes.c_ssize_t

user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
user32.RegisterClassExW.restype = wt.ATOM

user32.CreateWindowExW.argtypes = [
    wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD,
    ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
    wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID,
]
user32.CreateWindowExW.restype = wt.HWND

user32.DestroyWindow.argtypes = [wt.HWND]
user32.DestroyWindow.restype = wt.BOOL

user32.MoveWindow.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.BOOL]
user32.MoveWindow.restype = wt.BOOL

user32.InvalidateRect.argtypes = [wt.HWND, ctypes.c_void_p, wt.BOOL]
user32.InvalidateRect.restype = wt.BOOL

kernel32.GetModuleHandleW.argtypes = [wt.LPCWSTR]
kernel32.GetModuleHandleW.restype = wt.HMODULE

_mag_initialized = False
_host_class_registered = False


def _host_wnd_proc(hwnd: int, msg: int, wparam: int, lparam: int) -> int:
    return user32.DefWindowProcW(hwnd, msg, wparam, lparam)


_WND_PROC_CB = WNDPROC(_host_wnd_proc)


def mag_initialize() -> bool:
    global _mag_initialized
    if magnification is None:
        return False
    if _mag_initialized:
        return True
    try:
        if magnification.MagInitialize():
            _mag_initialized = True
            return True
    except Exception as exc:
        logger.debug("MagInitialize failed: %s", exc)
    return False


def mag_uninitialize() -> None:
    global _mag_initialized
    if magnification is None or not _mag_initialized:
        return
    try:
        magnification.MagUninitialize()
    except Exception:
        pass
    _mag_initialized = False


def _ensure_host_class() -> bool:
    global _host_class_registered
    if _host_class_registered:
        return True
    try:
        hinst = kernel32.GetModuleHandleW(None)
        wc = WNDCLASSEXW()
        wc.cbSize = ctypes.sizeof(WNDCLASSEXW)
        wc.lpfnWndProc = _WND_PROC_CB
        wc.hInstance = hinst
        wc.lpszClassName = HOST_CLASS_NAME
        atom = user32.RegisterClassExW(ctypes.byref(wc))
        if atom or ctypes.get_last_error() == 1410:  # ERROR_CLASS_ALREADY_EXISTS
            _host_class_registered = True
            return True
    except Exception as exc:
        logger.debug("RegisterClassExW for magnifier host failed: %s", exc)
    return False


class MagnifierOverlay:
    """Per-window hardware-accelerated Magnification API color-effect overlay."""

    def __init__(self, target_hwnd: int, matrix: Sequence[Sequence[float]] = SMART_DARK_MATRIX) -> None:
        self.target_hwnd = target_hwnd
        self.host_hwnd: int = 0
        self.mag_hwnd: int = 0
        self._matrix = matrix
        self._visible = False

    def create(self, rect: Tuple[int, int, int, int]) -> bool:
        if not mag_initialize() or not _ensure_host_class():
            return False
        try:
            x, y, right, bottom = rect
            w = max(1, right - x)
            h = max(1, bottom - y)
            hinst = kernel32.GetModuleHandleW(None)

            ex_style = (
                WS_EX_LAYERED
                | WS_EX_TRANSPARENT
                | WS_EX_TOOLWINDOW
                | WS_EX_NOACTIVATE
                | WS_EX_TOPMOST
            )
            self.host_hwnd = int(
                user32.CreateWindowExW(
                    ex_style,
                    HOST_CLASS_NAME,
                    "WinFluxDarkOverlay",
                    WS_POPUP,
                    x, y, w, h,
                    0, 0, hinst, 0,
                )
                or 0
            )
            if not self.host_hwnd:
                return False

            # Magnification API requires SetLayeredWindowAttributes on host window
            user32.SetLayeredWindowAttributes(self.host_hwnd, 0, 255, LWA_ALPHA)

            self.mag_hwnd = int(
                user32.CreateWindowExW(
                    0,
                    WC_MAGNIFIER,
                    "MagnifierWindow",
                    WS_CHILD | WS_VISIBLE,
                    0, 0, w, h,
                    self.host_hwnd, 0, hinst, 0,
                )
                or 0
            )
            if not self.mag_hwnd:
                self.destroy()
                return False

            # 1:1 identity transform (no zoom, pure color filter)
            transform = MAGTRANSFORM()
            transform.v[0][0] = 1.0
            transform.v[1][1] = 1.0
            transform.v[2][2] = 1.0
            magnification.MagSetWindowTransform(self.mag_hwnd, ctypes.byref(transform))

            # Exclude our own host window so it never recursively magnifies itself
            self.set_excluded_hwnds([self.host_hwnd])

            # Apply color effect matrix
            self.set_color_matrix(self._matrix)

            # Set source rect and show
            self.update_rect(rect, show=True)
            return True
        except Exception as exc:
            logger.debug("MagnifierOverlay.create error: %s", exc)
            self.destroy()
            return False

    def set_excluded_hwnds(self, hwnds: Sequence[int]) -> bool:
        if not self.mag_hwnd or magnification is None:
            return False
        try:
            valid = [h for h in hwnds if h]
            if not valid:
                return False
            arr = (wt.HWND * len(valid))(*valid)
            return bool(magnification.MagSetWindowFilterList(self.mag_hwnd, MW_FILTERMODE_EXCLUDE, len(valid), arr))
        except Exception:
            return False

    def set_color_matrix(self, matrix: Sequence[Sequence[float]]) -> bool:
        if not self.mag_hwnd or magnification is None:
            return False
        try:
            effect = MAGCOLOREFFECT()
            for r in range(5):
                for c in range(5):
                    effect.transform[r][c] = float(matrix[r][c])
            return bool(magnification.MagSetColorEffect(self.mag_hwnd, ctypes.byref(effect)))
        except Exception as exc:
            logger.debug("MagSetColorEffect error: %s", exc)
            return False

    def update_rect(self, rect: Tuple[int, int, int, int], show: bool = True) -> None:
        if not self.host_hwnd or not self.mag_hwnd or magnification is None:
            return
        try:
            if not show:
                if self._visible:
                    user32.ShowWindow(self.host_hwnd, SW_HIDE)
                    self._visible = False
                return

            x, y, right, bottom = rect
            w = max(1, right - x)
            h = max(1, bottom - y)

            flags = SWP_NOACTIVATE | SWP_SHOWWINDOW
            user32.SetWindowPos(self.host_hwnd, HWND_TOPMOST, x, y, w, h, flags)
            user32.MoveWindow(self.mag_hwnd, 0, 0, w, h, True)

            src = wt.RECT(x, y, right, bottom)
            magnification.MagSetWindowSource(self.mag_hwnd, src)
            user32.InvalidateRect(self.mag_hwnd, None, True)
            self._visible = True
        except Exception as exc:
            logger.debug("MagnifierOverlay.update_rect error: %s", exc)

    def hide(self) -> None:
        if self.host_hwnd and self._visible:
            try:
                user32.ShowWindow(self.host_hwnd, SW_HIDE)
                self._visible = False
            except Exception:
                pass

    def destroy(self) -> None:
        try:
            if self.mag_hwnd:
                user32.DestroyWindow(self.mag_hwnd)
                self.mag_hwnd = 0
            if self.host_hwnd:
                user32.DestroyWindow(self.host_hwnd)
                self.host_hwnd = 0
        except Exception:
            pass
        self._visible = False
