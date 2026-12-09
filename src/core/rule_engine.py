"""Automatic per-executable rule engine (config.json auto_rules)."""

from __future__ import annotations

import logging
from typing import Callable, Dict, Set

from PySide6.QtCore import QObject, QTimer

from src.core.config import ConfigManager
from src.win32_api.user32 import enum_visible_windows, get_window_exe_name, is_valid_window

logger = logging.getLogger(__name__)


class RuleEngine(QObject):
    """Watches newly opened windows and applies matching per-exe rules automatically."""

    def __init__(
        self,
        config: ConfigManager,
        apply_pin: Callable[[int, bool], None],
        apply_opacity: Callable[[int, int], None],
        apply_click_through: Callable[[int, bool], None],
        apply_dark_mode: Callable[[int, bool], None],
    ) -> None:
        super().__init__()
        self.config = config
        self._apply_pin = apply_pin
        self._apply_opacity = apply_opacity
        self._apply_click_through = apply_click_through
        self._apply_dark_mode = apply_dark_mode
        self._applied_hwnds: Set[int] = set()

        self._timer = QTimer(self)
        self._timer.setInterval(1200)
        self._timer.timeout.connect(self._scan_windows)

    def start(self) -> None:
        self._timer.start()

    def stop(self) -> None:
        self._timer.stop()

    def reset_applied_cache(self) -> None:
        """Allow rules to be re-evaluated immediately after user edits rules."""
        self._applied_hwnds.clear()
        self._scan_windows()

    def _scan_windows(self) -> None:
        try:
            active_rules: Dict[str, dict] = {}
            for rule in self.config.auto_rules:
                if rule.get("enabled", True):
                    exe = str(rule.get("exe", "")).strip().lower()
                    if exe:
                        active_rules[exe] = rule

            if not active_rules:
                return

            # Prune closed windows from cache
            self._applied_hwnds = {h for h in self._applied_hwnds if is_valid_window(h)}

            for hwnd in enum_visible_windows():
                if hwnd in self._applied_hwnds:
                    continue
                exe = get_window_exe_name(hwnd)
                if not exe or exe not in active_rules:
                    continue
                rule = active_rules[exe]
                self._applied_hwnds.add(hwnd)
                self._apply_rule(hwnd, rule)
        except Exception as exc:
            logger.debug("RuleEngine scan error: %s", exc)

    def _apply_rule(self, hwnd: int, rule: dict) -> None:
        try:
            if rule.get("always_on_top"):
                self._apply_pin(hwnd, True)
            opacity = int(rule.get("opacity", 100))
            if 15 <= opacity < 100:
                self._apply_opacity(hwnd, opacity)
            if rule.get("click_through"):
                self._apply_click_through(hwnd, True)
            if rule.get("dark_mode"):
                self._apply_dark_mode(hwnd, True)
        except Exception as exc:
            logger.debug("Failed applying auto-rule to hwnd=%s: %s", hwnd, exc)
