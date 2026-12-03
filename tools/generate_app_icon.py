"""从 resources/app_icon.svg 生成 app.ico / app_icon.png。运行：python tools/generate_app_icon.py"""

from __future__ import annotations

import struct
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SVG = ROOT / "resources" / "app_icon.svg"
OUT_ICO = ROOT / "resources" / "app.ico"
OUT_PNG = ROOT / "resources" / "app_icon.png"
SIZES = (16, 32, 48, 64, 128, 256)


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def _write_png_bytes(rgba: memoryview, w: int, h: int) -> bytes:
    rows = []
    stride = w * 4
    raw = bytes(rgba)
    for y in range(h):
        rows.append(b"\x00" + raw[y * stride : (y + 1) * stride])
    compressed = zlib.compress(b"".join(rows), 9)
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", compressed)
        + _png_chunk(b"IEND", b"")
    )


def _write_ico(path: Path, png_blobs: list[tuple[int, bytes]]) -> None:
    count = len(png_blobs)
    header = struct.pack("<HHH", 0, 1, count)
    offset = 6 + 16 * count
    entries = bytearray()
    blobs = bytearray()
    for size, png in png_blobs:
        w = h = size if size < 256 else 0
        entries.extend(
            struct.pack("<BBBBHHII", w, h, 0, 0, 1, 32, len(png), offset)
        )
        blobs.extend(png)
        offset += len(png)
    path.write_bytes(header + bytes(entries) + bytes(blobs))


def main() -> None:
    if not SVG.is_file():
        raise SystemExit(f"找不到 {SVG}")

    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer
    from PySide6.QtWidgets import QApplication

    app = QApplication(sys.argv[:1])
    renderer = QSvgRenderer(str(SVG))
    if not renderer.isValid():
        raise SystemExit(f"无效 SVG：{SVG}")

    png_blobs: list[tuple[int, bytes]] = []
    for size in SIZES:
        img = QImage(size, size, QImage.Format.Format_ARGB32)
        img.fill(Qt.GlobalColor.transparent)
        painter = QPainter(img)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        renderer.render(painter)
        painter.end()
        png = _write_png_bytes(img.bits(), size, size)
        png_blobs.append((size, png))
        if size == 256:
            OUT_PNG.write_bytes(png)

    _write_ico(OUT_ICO, png_blobs)
    print(f"已写入 {OUT_ICO}、{OUT_PNG}")


if __name__ == "__main__":
    main()