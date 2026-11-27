"""Safe PIL thumbnail & image verification helper."""

from __future__ import annotations

from pathlib import Path
from typing import Optional


def create_thumbnail(src_path: Path, dest_path: Path, max_size: tuple[int, int] = (512, 512)) -> Optional[Path]:
    try:
        from PIL import Image  # type: ignore[import-not-found]
    except ImportError:
        return None
    if not src_path.is_file():
        return None
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src_path) as img:
        img.thumbnail(max_size)
        img.save(dest_path)
    return dest_path
