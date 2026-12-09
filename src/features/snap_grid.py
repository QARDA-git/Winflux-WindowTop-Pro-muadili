"""Window Snap & Grid placement feature (Halves, 4 Corners, 3 Columns, Center)."""

from __future__ import annotations

from src.win32_api.dwm import get_extended_frame_bounds
from src.win32_api.user32 import (
    get_foreground_window,
    get_monitor_work_area,
    get_window_rect,
    is_manageable_window,
    is_valid_window,
    set_window_pos_rect,
)


class SnapGridFeature:
    """Places windows into precise screen grid zones using SetWindowPos."""

    ZONES = (
        "left",
        "right",
        "top_left",
        "top_right",
        "bottom_left",
        "bottom_right",
        "col_1",
        "col_2",
        "col_3",
        "center",
    )

    def snap_active(self, zone: str) -> bool:
        hwnd = get_foreground_window()
        if not is_manageable_window(hwnd):
            return False
        return self.snap(hwnd, zone)

    def snap(self, hwnd: int, zone: str) -> bool:
        if not is_valid_window(hwnd):
            return False

        wl, wt, wr, wb = get_monitor_work_area(hwnd)
        mw = wr - wl
        mh = wb - wt
        half_w = mw // 2
        half_h = mh // 2
        third_w = mw // 3

        if zone == "left":
            x, y, w, h = wl, wt, half_w, mh
        elif zone == "right":
            x, y, w, h = wl + half_w, wt, mw - half_w, mh
        elif zone == "top_left":
            x, y, w, h = wl, wt, half_w, half_h
        elif zone == "top_right":
            x, y, w, h = wl + half_w, wt, mw - half_w, half_h
        elif zone == "bottom_left":
            x, y, w, h = wl, wt + half_h, half_w, mh - half_h
        elif zone == "bottom_right":
            x, y, w, h = wl + half_w, wt + half_h, mw - half_w, mh - half_h
        elif zone == "col_1":
            x, y, w, h = wl, wt, third_w, mh
        elif zone == "col_2":
            x, y, w, h = wl + third_w, wt, third_w, mh
        elif zone == "col_3":
            x, y, w, h = wl + 2 * third_w, wt, mw - 2 * third_w, mh
        elif zone == "center":
            w = int(mw * 0.72)
            h = int(mh * 0.80)
            x = wl + (mw - w) // 2
            y = wt + (mh - h) // 2
        else:
            return False

        # Compensate for invisible Windows 10/11 DWM drop-shadow borders
        pad_l, pad_t, pad_r, pad_b = self._compute_dwm_padding(hwnd)
        return set_window_pos_rect(
            hwnd,
            x - pad_l,
            y - pad_t,
            w + pad_l + pad_r,
            h + pad_t + pad_b,
            no_zorder=True,
            no_activate=False,
        )

    @staticmethod
    def _compute_dwm_padding(hwnd: int) -> tuple[int, int, int, int]:
        win_r = get_window_rect(hwnd)
        ext_r = get_extended_frame_bounds(hwnd)
        if not win_r or not ext_r:
            return (0, 0, 0, 0)
        pad_l = max(0, ext_r[0] - win_r[0])
        pad_t = max(0, ext_r[1] - win_r[1])
        pad_r = max(0, win_r[2] - ext_r[2])
        pad_b = max(0, win_r[3] - ext_r[3])
        return (pad_l, pad_t, pad_r, pad_b)
