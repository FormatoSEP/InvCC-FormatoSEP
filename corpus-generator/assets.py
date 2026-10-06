"""Generate deterministic synthetic image assets."""

from __future__ import annotations

import binascii
from pathlib import Path
import random
import struct
import zlib


def png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    """Encode one PNG chunk with its length and CRC checksum."""
    checksum = binascii.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", checksum)


def write_synthetic_png(
    path: Path, seed: int, width: int = 640, height: int = 360
) -> None:
    """Write a deterministic RGB PNG using only the Python standard library."""
    rng = random.Random(seed)
    pixels = bytearray([248, 248, 248]) * (width * height)

    def set_pixel(x: int, y: int, color: tuple[int, int, int]) -> None:
        """Set one pixel when its coordinates fall inside the image."""
        if 0 <= x < width and 0 <= y < height:
            offset = (y * width + x) * 3
            pixels[offset : offset + 3] = bytes(color)

    def rectangle(
        x0: int, y0: int, x1: int, y1: int, color: tuple[int, int, int]
    ) -> None:
        """Fill a clipped rectangular region with one RGB color."""
        for y in range(max(0, y0), min(height, y1)):
            start = (y * width + max(0, x0)) * 3
            end = (y * width + min(width, x1)) * 3
            pixels[start:end] = bytes(color) * ((end - start) // 3)

    def line(
        x0: int,
        y0: int,
        x1: int,
        y1: int,
        color: tuple[int, int, int],
        thickness: int = 3,
    ) -> None:
        """Draw a thick line between two points with Bresenham's algorithm."""
        dx = abs(x1 - x0)
        sx = 1 if x0 < x1 else -1
        dy = -abs(y1 - y0)
        sy = 1 if y0 < y1 else -1
        error = dx + dy
        while True:
            for ox in range(-thickness // 2, thickness // 2 + 1):
                for oy in range(-thickness // 2, thickness // 2 + 1):
                    set_pixel(x0 + ox, y0 + oy, color)
            if x0 == x1 and y0 == y1:
                break
            doubled = 2 * error
            if doubled >= dy:
                error += dy
                x0 += sx
            if doubled <= dx:
                error += dx
                y0 += sy

    palette = (
        (45, 106, 166),
        (76, 145, 65),
        (210, 118, 39),
        (143, 88, 165),
        (190, 60, 67),
    )
    rectangle(55, 35, 58, height - 45, (70, 70, 70))
    rectangle(55, height - 48, width - 35, height - 45, (70, 70, 70))

    points: list[tuple[int, int]] = []
    for point_index in range(8):
        x = 75 + point_index * 70
        y = rng.randint(65, height - 75)
        points.append((x, y))
        color = rng.choice(palette)
        rectangle(x - 6, y - 6, x + 7, y + 7, color)
    plot_color = rng.choice(palette)
    for first, second in zip(points, points[1:]):
        line(*first, *second, plot_color)

    raw_rows = bytearray()
    row_size = width * 3
    for y in range(height):
        raw_rows.append(0)
        start = y * row_size
        raw_rows.extend(pixels[start : start + row_size])

    png = bytearray(b"\x89PNG\r\n\x1a\n")
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    png.extend(png_chunk(b"IHDR", header))
    png.extend(png_chunk(b"IDAT", zlib.compress(bytes(raw_rows), 9)))
    png.extend(png_chunk(b"IEND", b""))
    path.write_bytes(png)
