"""WinFlux entry point."""

from __future__ import annotations

import logging
import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from src.core.app import WinFluxApplication, acquire_single_instance_mutex


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    mutex = acquire_single_instance_mutex()
    if mutex is None:
        return 0

    # Ensure crisp DPI scaling on Windows 10/11 HiDPI monitors
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    qt_app = QApplication(sys.argv)
    qt_app.setApplicationName("WinFlux")
    qt_app.setApplicationDisplayName("WinFlux")

    controller = WinFluxApplication(qt_app)
    qt_app.aboutToQuit.connect(controller.hotkeys.unregister_all)
    return qt_app.exec()


if __name__ == "__main__":
    sys.exit(main())
