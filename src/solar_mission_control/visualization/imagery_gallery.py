"""Solar imagery gallery metadata builder reading observation_time_utc from downloads."""

from __future__ import annotations

from typing import List, Sequence

from solar_mission_control.reporting.plate_registry import PlateRecord
from solar_mission_control.transport.image_download import DownloadedImage


def build_imagery_plates(images: Sequence[DownloadedImage], release_root_rel: str = "images") -> List[PlateRecord]:
    plates: List[PlateRecord] = []
    for img in images:
        if not img.ok or img.path is None:
            continue
        plates.append(
            PlateRecord(
                key=img.key,
                title=f"Solar Imagery: {img.key}",
                relative_path=f"{release_root_rel}/{img.path.name}",
                observation_time_utc=img.observation_time_utc,
                context_only=True,
                category="imagery",
            )
        )
    return plates
