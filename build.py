"""One-click PyInstaller build script for WinFlux (--onefile --windowed)."""

from __future__ import annotations

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
ICON_SCRIPT = os.path.join(ROOT, "assets", "generate_icons.py")
ICON_PATH = os.path.join(ROOT, "assets", "app.ico")
ENTRY_POINT = os.path.join(ROOT, "main.py")


def ensure_icon() -> None:
    if not os.path.exists(ICON_PATH):
        print("[1/2] Generating application icon (assets/app.ico)...")
        subprocess.check_call([sys.executable, ICON_SCRIPT])


def build_exe() -> None:
    ensure_icon()
    print("[2/2] Building standalone WinFlux.exe with PyInstaller...")

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name",
        "WinFlux",
        "--icon",
        ICON_PATH,
        "--add-data",
        f"{ICON_PATH};assets",
        # Exclude unused heavy standard/third-party modules for smaller EXE
        "--exclude-module",
        "tkinter",
        "--exclude-module",
        "unittest",
        "--exclude-module",
        "email",
        "--exclude-module",
        "http",
        "--exclude-module",
        "xmlrpc",
        "--exclude-module",
        "pydoc",
        "--exclude-module",
        "PySide6.QtWebEngineCore",
        "--exclude-module",
        "PySide6.QtWebEngineWidgets",
        "--exclude-module",
        "PySide6.QtQml",
        "--exclude-module",
        "PySide6.QtQuick",
        "--exclude-module",
        "PySide6.Qt3DCore",
        "--exclude-module",
        "PySide6.QtMultimedia",
        "--exclude-module",
        "PySide6.QtCharts",
        "--exclude-module",
        "PySide6.QtSql",
        ENTRY_POINT,
    ]

    subprocess.check_call(cmd, cwd=ROOT)
    out_exe = os.path.join(ROOT, "dist", "WinFlux.exe")
    if os.path.exists(out_exe):
        size_mb = os.path.getsize(out_exe) / (1024 * 1024)
        print(f"\nBuild succeeded: {out_exe} ({size_mb:.1f} MB)")
    else:
        raise RuntimeError("PyInstaller finished, but dist/WinFlux.exe was not found.")


if __name__ == "__main__":
    build_exe()
