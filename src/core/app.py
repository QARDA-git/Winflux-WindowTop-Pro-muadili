"""Main WinFlux application coordinator."""

from __future__ import annotations

import ctypes
import logging
import sys

from PySide6.QtWidgets import QApplication

from src.core.config import ConfigManager
from src.core.hotkey_manager import (
    MOD_ALT,
    MOD_CONTROL,
    VK_DOWN,
    VK_LEFT,
    VK_NUMPAD1,
    VK_NUMPAD3,
    VK_NUMPAD4,
    VK_NUMPAD5,
    VK_NUMPAD6,
    VK_NUMPAD7,
    VK_NUMPAD9,
    VK_RIGHT,
    VK_SPACE,
    VK_UP,
    HotkeyManager,
)
from src.core.rule_engine import RuleEngine
from src.core.window_state import WindowStateManager
from src.features.always_on_top import AlwaysOnTopFeature
from src.features.click_through import ClickThroughFeature
from src.features.dark_mode import DarkModeFeature
from src.features.focus_border import FocusBorderOverlay
from src.features.opacity import OpacityFeature
from src.features.pip_shrink import PiPShrinkFeature
from src.features.snap_grid import SnapGridFeature
from src.ui.floating_toolbar import FloatingToolbar
from src.ui.settings_dialog import SettingsDialog
from src.ui.tray_icon import TrayController, create_app_icon
from src.win32_api.user32 import kernel32

logger = logging.getLogger(__name__)

ERROR_ALREADY_EXISTS = 183


class WinFluxApplication:
    """Orchestrates all WinFlux features, hotkeys, overlays, and system tray."""

    def __init__(self, qt_app: QApplication) -> None:
        self.qt_app = qt_app
        self.qt_app.setQuitOnLastWindowClosed(False)
        self.qt_app.setWindowIcon(create_app_icon())

        self.config = ConfigManager()
        self.state = WindowStateManager()
        self.hotkeys = HotkeyManager()
        self.qt_app.installNativeEventFilter(self.hotkeys)

        # Features
        self.always_on_top = AlwaysOnTopFeature(self.state, self.config)
        self.opacity = OpacityFeature(self.state, self.config)
        self.click_through = ClickThroughFeature(self.state, self.config)
        self.pip_shrink = PiPShrinkFeature(self.state)
        self.snap_grid = SnapGridFeature()
        self.focus_border = FocusBorderOverlay(self.config)

        # Floating toolbar
        self.floating_toolbar = FloatingToolbar(
            config=self.config,
            state=self.state,
            on_toggle_pin=self.always_on_top.toggle,
            on_set_opacity=self.opacity.set_opacity,
            on_toggle_ghost=self.click_through.toggle,
            on_toggle_pip=self.pip_shrink.toggle_shrink,
            on_toggle_dark=self._toggle_dark_mode,
            on_snap=self.snap_grid.snap,
        )

        # Dark mode magnifier (excludes our own floating toolbar & focus border)
        self.dark_mode = DarkModeFeature(
            state=self.state,
            config=self.config,
            get_excluded_hwnds=self._get_own_overlay_hwnds,
            on_already_dark=self._notify_already_dark,
        )

        # Auto rule engine
        self.rule_engine = RuleEngine(
            config=self.config,
            apply_pin=self.always_on_top.set_pinned,
            apply_opacity=self.opacity.set_opacity,
            apply_click_through=self.click_through.set_click_through,
            apply_dark_mode=self.dark_mode.set_dark_mode,
        )

        # System Tray
        self.tray = TrayController(
            config=self.config,
            state=self.state,
            on_start_pin_mode=self.always_on_top.start_pin_mode,
            on_unpin=lambda h: self.always_on_top.set_pinned(h, False),
            on_exit_ghost=lambda h: self.click_through.set_click_through(h, False),
            on_restore_pip=self.pip_shrink.restore,
            on_disable_dark=lambda h: self.dark_mode.set_dark_mode(h, False),
            on_toggle_focus_border=self.focus_border.set_enabled,
            on_toggle_toolbar=self._set_toolbar_enabled,
            on_open_settings=self.open_settings,
            on_reset_all=self.reset_all,
            on_quit=self.shutdown,
        )

        self._settings_dialog: SettingsDialog | None = None

        self._register_hotkeys()
        self.focus_border.refresh_config()
        self.rule_engine.start()

        self.tray.notify(
            "WinFlux Başlatıldı",
            "Sistem tepsisinde çalışıyor. Ctrl+Alt+T (Üstte Tut) | Ctrl+Alt+G (Hayalet Mod) | Ctrl+Alt+P (PiP)",
        )

    def _toggle_dark_mode(self, hwnd: int) -> None:
        self.dark_mode.toggle(hwnd)

    def _notify_already_dark(self, window_title: str) -> None:
        short = window_title if len(window_title) <= 45 else window_title[:42] + "..."
        self.tray.notify(
            "Karanlık Mod Atlandı",
            f"'{short}' zaten koyu arkaplana sahip olduğu için açık renge çevrilmedi.",
        )

    def _get_own_overlay_hwnds(self) -> list[int]:
        hwnds: list[int] = []
        for widget in (self.floating_toolbar, self.focus_border):
            if widget.isVisible():
                hwnds.append(int(widget.winId()))
        return hwnds

    def _set_toolbar_enabled(self, enabled: bool) -> None:
        self.config.set("floating_toolbar_enabled", bool(enabled))
        if not enabled:
            self.floating_toolbar.hide()

    def _register_hotkeys(self) -> None:
        ctrl_alt = MOD_CONTROL | MOD_ALT

        self.hotkeys.register(ctrl_alt, ord("T"), self.always_on_top.toggle_active, "AlwaysOnTop")
        self.hotkeys.register(ctrl_alt, VK_UP, self.opacity.increase_active, "OpacityUp")
        self.hotkeys.register(ctrl_alt, VK_DOWN, self.opacity.decrease_active, "OpacityDown")
        self.hotkeys.register(ctrl_alt, ord("G"), self.click_through.toggle_active, "GhostMode")
        self.hotkeys.register(ctrl_alt, ord("P"), self.pip_shrink.shrink_active, "PiPShrink")
        self.hotkeys.register(ctrl_alt, ord("D"), self.dark_mode.toggle_active, "ForceDarkMode")
        self.hotkeys.register(ctrl_alt, VK_SPACE, self.floating_toolbar.toggle_for_active_window, "ToolbarToggle")

        # Snap / Grid hotkeys
        self.hotkeys.register(ctrl_alt, VK_LEFT, lambda: self.snap_grid.snap_active("left"), "SnapLeft")
        self.hotkeys.register(ctrl_alt, VK_RIGHT, lambda: self.snap_grid.snap_active("right"), "SnapRight")
        self.hotkeys.register(ctrl_alt, VK_NUMPAD7, lambda: self.snap_grid.snap_active("top_left"), "SnapTopLeft")
        self.hotkeys.register(ctrl_alt, VK_NUMPAD9, lambda: self.snap_grid.snap_active("top_right"), "SnapTopRight")
        self.hotkeys.register(ctrl_alt, VK_NUMPAD1, lambda: self.snap_grid.snap_active("bottom_left"), "SnapBottomLeft")
        self.hotkeys.register(ctrl_alt, VK_NUMPAD3, lambda: self.snap_grid.snap_active("bottom_right"), "SnapBottomRight")
        self.hotkeys.register(ctrl_alt, VK_NUMPAD4, lambda: self.snap_grid.snap_active("col_1"), "SnapCol1")
        self.hotkeys.register(ctrl_alt, VK_NUMPAD5, lambda: self.snap_grid.snap_active("col_2"), "SnapCol2")
        self.hotkeys.register(ctrl_alt, VK_NUMPAD6, lambda: self.snap_grid.snap_active("col_3"), "SnapCol3")
        self.hotkeys.register(ctrl_alt, ord("C"), lambda: self.snap_grid.snap_active("center"), "SnapCenter")

    def open_settings(self) -> None:
        if self._settings_dialog is not None and self._settings_dialog.isVisible():
            self._settings_dialog.raise_()
            self._settings_dialog.activateWindow()
            return
        self._settings_dialog = SettingsDialog(self.config, self._on_settings_saved)
        self._settings_dialog.show()
        self._settings_dialog.raise_()
        self._settings_dialog.activateWindow()

    def _on_settings_saved(self) -> None:
        self.focus_border.refresh_config()
        self.dark_mode.refresh_style()
        self.rule_engine.reset_applied_cache()
        if not self.config.get("floating_toolbar_enabled", True):
            self.floating_toolbar.hide()

    def reset_all(self) -> None:
        """Restore every managed window back to its normal Windows state."""
        self.pip_shrink.reset_all()
        self.dark_mode.reset_all()
        self.click_through.reset_all()
        self.always_on_top.reset_all()
        self.opacity.reset_all()
        self.state.clear()
        self.tray.notify("WinFlux", "Tüm pencereler varsayılan durumuna sıfırlandı.")

    def shutdown(self) -> None:
        self.rule_engine.stop()
        self.hotkeys.unregister_all()
        self.pip_shrink.reset_all()
        self.dark_mode.shutdown()
        self.click_through.reset_all()
        self.always_on_top.reset_all()
        self.opacity.reset_all()
        self.focus_border.hide()
        self.floating_toolbar.hide()
        self.tray.tray.hide()
        self.qt_app.quit()


def acquire_single_instance_mutex(name: str = "Global\\WinFluxSingleInstanceMutex") -> int | None:
    """Prevent launching duplicate WinFlux instances simultaneously."""
    try:
        mutex = kernel32.CreateMutexW(None, False, name)
        if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
            if mutex:
                kernel32.CloseHandle(mutex)
            return None
        return int(mutex) if mutex else None
    except Exception:
        return 1
