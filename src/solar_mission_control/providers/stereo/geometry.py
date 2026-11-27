"""STEREO-A spacecraft separation geometry helpers (geometry screening only)."""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class StereoGeometry:
    separation_angle_deg: float
    heliocentric_distance_au: float = 0.96
    note: str = "Geometry-only projection screening (not multi-viewpoint stereoscopic reconstruction)"


def compute_projection_factor(separation_angle_deg: float, cme_longitude_deg: float) -> float:
    """Return sin(angle) plane-of-sky projection factor bounded away from zero."""
    theta = math.radians(abs(separation_angle_deg - cme_longitude_deg))
    return max(0.25, abs(math.sin(theta)))
