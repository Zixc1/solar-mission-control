"""Historical geomagnetic storm analog lookup (context-only reference)."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional

from solar_mission_control.processing.finite_numbers import is_finite_number


def load_historical_storms() -> List[Dict[str, Any]]:
    data_path = Path(__file__).resolve().parent.parent / "assets" / "data" / "historical_storms.json"
    if data_path.is_file():
        return json.loads(data_path.read_text(encoding="utf-8"))
    return []


def find_nearest_storm_analog(
    kp: Optional[float],
    dst_nt: Optional[float] = None,
    speed_kms: Optional[float] = None,
) -> Optional[Dict[str, Any]]:
    """Return closest historical storm reference when geomagnetic conditions are active."""
    if not is_finite_number(kp) or float(kp) < 4.0:
        return None
    storms = load_historical_storms()
    if not storms:
        return None
    best = None
    best_dist = float("inf")
    for storm in storms:
        d = ((float(kp) - float(storm["peak_kp"])) / 2.0) ** 2
        if is_finite_number(dst_nt):
            d += ((float(dst_nt) - float(storm["min_dst_nt"])) / 120.0) ** 2
        if is_finite_number(speed_kms):
            d += ((float(speed_kms) - float(storm["peak_speed_kms"])) / 400.0) ** 2
        dist = math.sqrt(d)
        if dist < best_dist:
            best_dist = dist
            best = {**storm, "distance": round(dist, 3)}
    return best
