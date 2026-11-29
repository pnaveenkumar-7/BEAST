"""Generate the BEAST PWA icons without external image dependencies."""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

DASHBOARD_ASSETS = Path(__file__).resolve().parents[2] / "dashboard" / "assets"


def _rgba(red: int, green: int, blue: int, alpha: int = 255) -> bytes:
    return struct.pack("BBBB", red, green, blue, alpha)


def _inside_rounded_rect(
    x: float, y: float, left: float, top: float, right: float, bottom: float, radius: float
) -> bool:
    if x < left or x > right or y < top or y > bottom:
        return False
    center_x = min(max(x, left + radius), right - radius)
    center_y = min(max(y, top + radius), bottom - radius)
    return (x - center_x) ** 2 + (y - center_y) ** 2 <= radius**2


def _pixel(x: float, y: float, size: float) -> bytes:
    unit = size / 512
    if not _inside_rounded_rect(x, y, 46 * unit, 46 * unit, 466 * unit, 466 * unit, 72 * unit):
        return _rgba(11, 16, 32, 0)

    if not _inside_rounded_rect(x, y, 76 * unit, 76 * unit, 436 * unit, 436 * unit, 54 * unit):
        return _rgba(11, 16, 32)

    in_panel = 116 * unit <= x <= 396 * unit and 116 * unit <= y <= 396 * unit
    stem = 150 * unit <= x <= 190 * unit and 150 * unit <= y <= 362 * unit
    top_bar = 190 * unit <= y <= 230 * unit and 150 * unit <= x <= 316 * unit
    mid_bar = 236 * unit <= y <= 276 * unit and 150 * unit <= x <= 342 * unit
    low_bar = 282 * unit <= y <= 322 * unit and 150 * unit <= x <= 316 * unit
    lower_curve = (
        322 * unit <= y <= 362 * unit
        and 190 * unit <= x <= 316 * unit
        and ((x - 252 * unit) / 66 * unit) ** 2 + ((y - 322 * unit) / 40 * unit) ** 2 <= 1
    )
    if in_panel and (stem or top_bar or mid_bar or low_bar or lower_curve):
        return _rgba(56, 232, 208)
    return _rgba(17, 27, 48)


def _png_chunk(kind: bytes, data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data))
        + kind
        + data
        + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    )


def write_icon(size: int, destination: Path) -> None:
    samples = 2
    rows = bytearray()
    for y in range(size):
        rows.append(0)
        for x in range(size):
            totals = [0, 0, 0, 0]
            for sy in range(samples):
                for sx in range(samples):
                    px = (x + (sx + 0.5) / samples) * 512 / size
                    py = (y + (sy + 0.5) / samples) * 512 / size
                    color = _pixel(px, py, 512)
                    for index in range(4):
                        totals[index] += color[index]
            rows.extend(bytes(value // (samples * samples) for value in totals))

    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", header)
        + _png_chunk(b"IDAT", zlib.compress(bytes(rows), 9))
        + _png_chunk(b"IEND", b"")
    )
    destination.write_bytes(png)


def main() -> None:
    DASHBOARD_ASSETS.mkdir(parents=True, exist_ok=True)
    write_icon(192, DASHBOARD_ASSETS / "icon-192.png")
    write_icon(512, DASHBOARD_ASSETS / "icon-512.png")


if __name__ == "__main__":
    main()
