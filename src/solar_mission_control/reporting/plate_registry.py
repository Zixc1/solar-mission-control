"""Plate registry tracking figures and solar imagery with observation_time_utc."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class PlateRecord:
    key: str
    title: str
    relative_path: str
    observation_time_utc: Optional[str] = None
    context_only: bool = False
    category: str = "figure"  # figure | imagery | sdo | lasco | stereo | aurora | synoptic | lyra | psp | science_context
    caption: str = ""
    source: str = ""
    plate_number: Optional[int] = None
    section: str = "figures"
    source_dimensions: Optional[str] = None
    final_dimensions: Optional[str] = None
    science_fill_percent: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class PlateRegistry:
    """Collects figure and solar imagery plates rendered from a snapshot."""

    def __init__(self) -> None:
        self._plates: List[PlateRecord] = []

    def add(self, plate: PlateRecord) -> None:
        self._plates.append(plate)

    def all(self) -> List[PlateRecord]:
        return list(self._plates)

    def to_list(self) -> List[Dict[str, Any]]:
        return [p.to_dict() for p in self._plates]
