"""Configuration persistence manager (config.json)."""

from __future__ import annotations

import copy
import json
import logging
import os
import sys
from typing import Any, Dict, List

logger = logging.getLogger(__name__)


def get_app_base_dir() -> str:
    """Return directory containing the executable (when frozen) or project root."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


DEFAULT_CONFIG: Dict[str, Any] = {
    "floating_toolbar_enabled": True,
    "opacity_step": 10,
    "min_opacity": 15,
    "ghost_opacity": 55,
    "dark_mode_style": "smart",  # "smart" | "invert"
    "focus_border_enabled": False,
    "focus_border_color": "#38BDF8",
    "focus_border_width": 2,
    "show_pin_badges": True,
    "auto_rules": [
        {
            "exe": "vlc.exe",
            "always_on_top": True,
            "opacity": 90,
            "click_through": False,
            "dark_mode": False,
            "enabled": False,
        },
        {
            "exe": "calculatorapp.exe",
            "always_on_top": True,
            "opacity": 90,
            "click_through": False,
            "dark_mode": False,
            "enabled": False,
        },
    ],
}


class ConfigManager:
    """Loads, validates, and saves WinFlux configuration in config.json."""

    def __init__(self, path: str | None = None) -> None:
        self.path = path or os.path.join(get_app_base_dir(), "config.json")
        self.data: Dict[str, Any] = copy.deepcopy(DEFAULT_CONFIG)
        self.load()

    def load(self) -> None:
        if not os.path.exists(self.path):
            self.save()
            return
        try:
            with open(self.path, "r", encoding="utf-8") as fh:
                loaded = json.load(fh)
            if isinstance(loaded, dict):
                merged = copy.deepcopy(DEFAULT_CONFIG)
                merged.update(loaded)
                self.data = merged
        except Exception as exc:
            logger.warning("Failed to load config.json (%s), using defaults.", exc)
            self.data = copy.deepcopy(DEFAULT_CONFIG)

    def save(self) -> None:
        try:
            with open(self.path, "w", encoding="utf-8") as fh:
                json.dump(self.data, fh, indent=2, ensure_ascii=False)
        except Exception as exc:
            logger.warning("Failed to save config.json: %s", exc)

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    def set(self, key: str, value: Any, autosave: bool = True) -> None:
        self.data[key] = value
        if autosave:
            self.save()

    @property
    def auto_rules(self) -> List[Dict[str, Any]]:
        rules = self.data.get("auto_rules", [])
        return rules if isinstance(rules, list) else []

    def set_auto_rules(self, rules: List[Dict[str, Any]]) -> None:
        self.data["auto_rules"] = rules
        self.save()
