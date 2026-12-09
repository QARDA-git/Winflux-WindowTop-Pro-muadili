"""Generates a crisp multi-resolution assets/app.ico using PySide6 (zero extra deps)."""

from __future__ import annotations

import os
import struct
import sys

from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPen


def render_icon_png(size: int) -> bytes:
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)

    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    s = size / 64.0

    # Background rounded square
    p.setBrush(QColor("#0F172A"))
    p.setPen(QPen(QColor("#38BDF8"), max(1.5, 3.5 * s)))
    p.drawRoundedRect(int(4 * s), int(4 * s), int(56 * s), int(56 * s), int(14 * s), int(14 * s))

    # Back window
    p.setBrush(QColor("#1E293B"))
    p.setPen(QPen(QColor("#94A3B8"), max(1.0, 2.0 * s)))
    p.drawRoundedRect(int(13 * s), int(23 * s), int(28 * s), int(24 * s), int(4 * s), int(4 * s))

    # Front pinned window
    p.setBrush(QColor("#38BDF8"))
    p.setPen(QPen(QColor("#F8FAFC"), max(1.0, 2.0 * s)))
    p.drawRoundedRect(int(23 * s), int(14 * s), int(28 * s), int(24 * s), int(4 * s), int(4 * s))

    # Red pin dot
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#EF4444"))
    p.drawEllipse(int(42 * s), int(9 * s), int(13 * s), int(13 * s))

    p.end()

    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    return bytes(buf.data())


def build_ico(output_path: str) -> None:
    sizes = [16, 32, 48, 64, 128, 256]
    pngs = [(sz, render_icon_png(sz)) for sz in sizes]

    header = struct.pack("<HHH", 0, 1, len(pngs))
    offset = 6 + 16 * len(pngs)
    entries = bytearray()
    payload = bytearray()

    for sz, data in pngs:
        dim = 0 if sz >= 256 else sz
        entries += struct.pack(
            "<BBBBHHII",
            dim, dim, 0, 0, 1, 32, len(data), offset,
        )
        payload += data
        offset += len(data)

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "wb") as fh:
        fh.write(header)
        fh.write(entries)
        fh.write(payload)


def main() -> None:
    app = QGuiApplication.instance() or QGuiApplication(sys.argv)
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app.ico")
    build_ico(out)
    print(f"Generated icon: {out}")


if __name__ == "__main__":
    main()
