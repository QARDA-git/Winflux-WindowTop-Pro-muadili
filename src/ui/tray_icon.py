"""System Tray Icon with live managed window lists, Pin Mode, and Reset All."""

from __future__ import annotations

import os
import sys
from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from src.core.config import ConfigManager, get_app_base_dir
from src.core.window_state import WindowStateManager


def create_app_icon() -> QIcon:
    """Load assets/app.ico if present (including PyInstaller _MEIPASS), otherwise render vector icon."""
    candidates = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(os.path.join(meipass, "assets", "app.ico"))
    candidates.append(os.path.join(get_app_base_dir(), "assets", "app.ico"))

    for ico_path in candidates:
        if os.path.exists(ico_path):
            icon = QIcon(ico_path)
            if not icon.isNull():
                return icon

    pix = QPixmap(64, 64)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    # Rounded dark-blue badge
    p.setBrush(QColor("#0F172A"))
    p.setPen(QPen(QColor("#38BDF8"), 3.5))
    p.drawRoundedRect(4, 4, 56, 56, 14, 14)

    # Stacked window glyph
    p.setBrush(QColor("#1E293B"))
    p.setPen(QPen(QColor("#94A3B8"), 2))
    p.drawRoundedRect(13, 22, 28, 24, 4, 4)

    p.setBrush(QColor("#38BDF8"))
    p.setPen(QPen(QColor("#F8FAFC"), 2))
    p.drawRoundedRect(23, 14, 28, 24, 4, 4)

    # Red pin dot
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#EF4444"))
    p.drawEllipse(42, 10, 12, 12)
    p.end()
    return QIcon(pix)


class TrayController:
    """Manages the Windows system tray icon and its live dynamic context menu."""

    def __init__(
        self,
        config: ConfigManager,
        state: WindowStateManager,
        on_start_pin_mode: Callable[[], None],
        on_unpin: Callable[[int], None],
        on_exit_ghost: Callable[[int], None],
        on_restore_pip: Callable[[int], None],
        on_disable_dark: Callable[[int], None],
        on_toggle_focus_border: Callable[[bool], None],
        on_toggle_toolbar: Callable[[bool], None],
        on_open_settings: Callable[[], None],
        on_reset_all: Callable[[], None],
        on_quit: Callable[[], None],
    ) -> None:
        self.config = config
        self.state = state
        self._on_start_pin_mode = on_start_pin_mode
        self._on_unpin = on_unpin
        self._on_exit_ghost = on_exit_ghost
        self._on_restore_pip = on_restore_pip
        self._on_disable_dark = on_disable_dark
        self._on_toggle_focus_border = on_toggle_focus_border
        self._on_toggle_toolbar = on_toggle_toolbar
        self._on_open_settings = on_open_settings
        self._on_reset_all = on_reset_all
        self._on_quit = on_quit

        self.tray = QSystemTrayIcon(create_app_icon())
        self.tray.setToolTip("WinFlux — Gelişmiş Pencere Yöneticisi")
        self.menu = QMenu()
        self.menu.aboutToShow.connect(self._rebuild_menu)
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self._on_activated)
        self.state.state_changed.connect(self._update_tooltip)
        self._rebuild_menu()
        self.tray.show()

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self._on_open_settings()

    def _update_tooltip(self) -> None:
        pinned = len(self.state.pinned_windows())
        ghost = len(self.state.click_through_windows())
        pip = len(self.state.shrunk_windows())
        self.tray.setToolTip(
            f"WinFlux — Sabit: {pinned} | Hayalet: {ghost} | PiP: {pip}"
        )

    def _rebuild_menu(self) -> None:
        self.menu.clear()

        act_pin_mode = QAction("📌 İğne Modu (Pencere Seç & Sabitle)", self.menu)
        act_pin_mode.triggered.connect(self._on_start_pin_mode)
        self.menu.addAction(act_pin_mode)

        self.menu.addSeparator()

        # Quick toggles
        act_toolbar = QAction("🎛️ Yüzen Kontrol Çubuğu", self.menu)
        act_toolbar.setCheckable(True)
        act_toolbar.setChecked(bool(self.config.get("floating_toolbar_enabled", True)))
        act_toolbar.toggled.connect(self._on_toggle_toolbar)
        self.menu.addAction(act_toolbar)

        act_border = QAction("✨ Odak Çerçevesi (Aktif Pencere Vurgusu)", self.menu)
        act_border.setCheckable(True)
        act_border.setChecked(bool(self.config.get("focus_border_enabled", False)))
        act_border.toggled.connect(self._on_toggle_focus_border)
        self.menu.addAction(act_border)

        self.menu.addSeparator()

        # Live lists of managed windows
        pinned = self.state.pinned_windows()
        pin_menu = self.menu.addMenu(f"📌 Sabitlenmiş Pencereler ({len(pinned)})")
        if pinned:
            for w in pinned:
                short = w.title if len(w.title) <= 42 else w.title[:39] + "..."
                act = QAction(f"✕ {short}", pin_menu)
                act.triggered.connect(lambda _c=False, h=w.hwnd: self._on_unpin(h))
                pin_menu.addAction(act)
        else:
            empty = QAction("(Sabitlenmiş pencere yok)", pin_menu)
            empty.setEnabled(False)
            pin_menu.addAction(empty)

        ghosts = self.state.click_through_windows()
        ghost_menu = self.menu.addMenu(f"👻 Hayalet Moddaki Pencereler ({len(ghosts)})")
        if ghosts:
            for w in ghosts:
                short = w.title if len(w.title) <= 42 else w.title[:39] + "..."
                act = QAction(f"✕ {short}", ghost_menu)
                act.triggered.connect(lambda _c=False, h=w.hwnd: self._on_exit_ghost(h))
                ghost_menu.addAction(act)
        else:
            empty = QAction("(Hayalet modda pencere yok)", ghost_menu)
            empty.setEnabled(False)
            ghost_menu.addAction(empty)

        pips = self.state.shrunk_windows()
        pip_menu = self.menu.addMenu(f"📺 Canlı PiP Pencereleri ({len(pips)})")
        if pips:
            for w in pips:
                short = w.title if len(w.title) <= 42 else w.title[:39] + "..."
                act = QAction(f"↗ Geri Yükle: {short}", pip_menu)
                act.triggered.connect(lambda _c=False, h=w.hwnd: self._on_restore_pip(h))
                pip_menu.addAction(act)
        else:
            empty = QAction("(Küçültülmüş pencere yok)", pip_menu)
            empty.setEnabled(False)
            pip_menu.addAction(empty)

        darks = self.state.dark_mode_windows()
        dark_menu = self.menu.addMenu(f"🌙 Karanlık Mod Pencereleri ({len(darks)})")
        if darks:
            for w in darks:
                short = w.title if len(w.title) <= 42 else w.title[:39] + "..."
                act = QAction(f"✕ {short}", dark_menu)
                act.triggered.connect(lambda _c=False, h=w.hwnd: self._on_disable_dark(h))
                dark_menu.addAction(act)
        else:
            empty = QAction("(Karanlık modda pencere yok)", dark_menu)
            empty.setEnabled(False)
            dark_menu.addAction(empty)

        self.menu.addSeparator()

        act_reset = QAction("🔄 Tümünü Sıfırla (Reset All)", self.menu)
        act_reset.triggered.connect(self._on_reset_all)
        self.menu.addAction(act_reset)

        act_settings = QAction("⚙️ Ayarlar & Otomatik Kurallar...", self.menu)
        act_settings.triggered.connect(self._on_open_settings)
        self.menu.addAction(act_settings)

        self.menu.addSeparator()

        act_quit = QAction("❌ Çıkış", self.menu)
        act_quit.triggered.connect(self._on_quit)
        self.menu.addAction(act_quit)

    def notify(self, title: str, message: str) -> None:
        self.tray.showMessage(title, message, QSystemTrayIcon.MessageIcon.Information, 2600)
