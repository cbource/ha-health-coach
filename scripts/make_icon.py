"""Generate the brand icons (a heart with a pulse line) with only the stdlib.

Usage: python scripts/make_icon.py
Writes custom_components/health_coach/brand/icon.png (256x256) and icon@2x.png
(512x512).
"""

from __future__ import annotations

import struct
import zlib
from itertools import pairwise
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "custom_components/health_coach/brand"


def _chunk(kind: bytes, data: bytes) -> bytes:
    body = kind + data
    return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))


def write_png(path: Path, size: int, pixel) -> None:
    """Write an RGBA PNG whose pixels come from ``pixel(x, y) -> (r, g, b, a)``."""
    raw = bytearray()
    for y in range(size):
        raw.append(0)
        for x in range(size):
            raw.extend(pixel(x, y))
    png = (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
        + _chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + _chunk(b"IEND", b"")
    )
    path.write_bytes(png)


def heart_value(px: float, py: float) -> float:
    """Implicit heart curve: <= 0 inside the heart. Coordinates in [-1.5, 1.5]."""
    return (px * px + py * py - 1) ** 3 - px * px * py**3


def make_pixel(size: int):
    """Return a pixel function for a ``size`` x ``size`` icon (4x4 supersampling)."""
    scale = 1.3 / (size / 2)
    pulse = [
        (-1.0, 0.1),
        (-0.55, 0.1),
        (-0.35, 0.65),
        (-0.05, -0.55),
        (0.2, 0.3),
        (0.35, 0.1),
        (1.0, 0.1),
    ]

    def pulse_distance(px: float, py: float) -> float:
        best = 9.0
        for (x1, y1), (x2, y2) in pairwise(pulse):
            dx, dy = x2 - x1, y2 - y1
            t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / (dx * dx + dy * dy)))
            best = min(best, ((px - (x1 + t * dx)) ** 2 + (py - (y1 + t * dy)) ** 2) ** 0.5)
        return best

    def pixel(x: int, y: int) -> tuple[int, int, int, int]:
        inside = 0
        on_pulse = 0
        for sx in range(4):
            for sy in range(4):
                px = (x + (sx + 0.5) / 4 - size / 2) * scale
                py = -(y + (sy + 0.5) / 4 - size / 2) * scale + 0.1
                if heart_value(px, py) <= 0:
                    inside += 1
                    if pulse_distance(px, py - 0.1 + 0.1) < 0.05:
                        on_pulse += 1
        if inside == 0:
            return (0, 0, 0, 0)
        alpha = int(255 * inside / 16)
        mix = on_pulse / inside
        shade = 0.85 + 0.15 * (y / size)
        red = int((228 * shade) * (1 - mix) + 255 * mix)
        green = int((52 * shade) * (1 - mix) + 255 * mix)
        blue = int((92 * shade) * (1 - mix) + 255 * mix)
        return (min(red, 255), min(green, 255), min(blue, 255), alpha)

    return pixel


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    write_png(OUT / "icon.png", 256, make_pixel(256))
    write_png(OUT / "icon@2x.png", 512, make_pixel(512))
    print("Wrote", OUT / "icon.png", "and", OUT / "icon@2x.png")
