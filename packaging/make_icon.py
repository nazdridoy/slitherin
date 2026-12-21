#!/usr/bin/env python3
"""Package Media/icon.png into platform app icons (PNG, Windows ICO, macOS ICNS).

Uses only pygame-ce and the Python standard library (zero Pillow dependency).
"""

from __future__ import annotations

import io
import os
from pathlib import Path
import struct
import subprocess
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

REPO_ROOT = Path(__file__).resolve().parent.parent
SOURCE_ICON = REPO_ROOT / "Media" / "icon.png"


def _save_png_bytes(surface: pygame.Surface) -> bytes:
    buf = io.BytesIO()
    pygame.image.save(surface, buf, "PNG")
    return buf.getvalue()


def _write_ico(base_icon: pygame.Surface, out_path: Path) -> None:
    """Write a multi-resolution PNG-in-ICO file (supported natively on Windows Vista+)."""
    sizes = (16, 32, 48, 64, 128, 256)
    entries: list[tuple[int, bytes]] = []
    for sz in sizes:
        scaled = pygame.transform.smoothscale(base_icon, (sz, sz))
        entries.append((sz, _save_png_bytes(scaled)))

    header = struct.pack("<HHH", 0, 1, len(entries))
    offset = 6 + 16 * len(entries)
    dir_bytes = bytearray()
    payload = bytearray()
    for sz, png_data in entries:
        dim = 0 if sz >= 256 else sz
        dir_bytes += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(png_data), offset)
        payload += png_data
        offset += len(png_data)

    out_path.write_bytes(header + bytes(dir_bytes) + bytes(payload))


def _write_icns(base_icon: pygame.Surface, out_path: Path) -> None:
    """Generate macOS .icns using built-in `iconutil` when running on macOS."""
    iconset = out_path.with_suffix(".iconset")
    iconset.mkdir(parents=True, exist_ok=True)
    specs = (
        ("icon_16x16.png", 16),
        ("icon_16x16@2x.png", 32),
        ("icon_32x32.png", 32),
        ("icon_32x32@2x.png", 64),
        ("icon_128x128.png", 128),
        ("icon_128x128@2x.png", 256),
        ("icon_256x256.png", 256),
        ("icon_256x256@2x.png", 512),
        ("icon_512x512.png", 512),
    )
    for name, sz in specs:
        scaled = pygame.transform.smoothscale(base_icon, (sz, sz))
        pygame.image.save(scaled, str(iconset / name))
    subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(out_path)], check=True)


def main() -> None:
    out_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("build/icon")
    src_path = Path(sys.argv[2]) if len(sys.argv) > 2 else SOURCE_ICON
    if not src_path.exists():
        raise FileNotFoundError(f"Source icon not found: {src_path}")

    pygame.init()
    pygame.display.set_mode((1, 1))
    base = pygame.image.load(str(src_path)).convert_alpha()
    if base.get_size() != (512, 512):
        base = pygame.transform.smoothscale(base, (512, 512))

    out_dir.mkdir(parents=True, exist_ok=True)
    pygame.image.save(base, str(out_dir / "slitherin.png"))
    _write_ico(base, out_dir / "slitherin.ico")
    if sys.platform == "darwin":
        _write_icns(base, out_dir / "slitherin.icns")
    pygame.quit()
    print(f"Packaged icons from {src_path} into {out_dir}")


if __name__ == "__main__":
    main()
