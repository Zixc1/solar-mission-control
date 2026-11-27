"""Single-viewpoint CME geometric deprojection screening (explicitly NOT stereoscopic reconstruction)."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any, Dict, Optional

from solar_mission_control.processing.finite_numbers import is_finite_number


@dataclass(frozen=True)
class CMEGeometryScreening:
    available: bool
    projected_speed_kms: Optional[float] = None
    deprojected_speed_kms: Optional[float] = None
    source_longitude_deg: Optional[float] = None
    earth_impact_likelihood: str = "UNKNOWN"
    method_disclaimer: str = "Single-viewpoint geometric screening only (not multi-spacecraft stereoscopic reconstruction)"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def screen_cme_geometry(
    projected_speed_kms: Optional[float],
    longitude_deg: Optional[float],
    half_angle_deg: Optional[float] = None,
) -> CMEGeometryScreening:
    """Apply basic cone/projection screening without overclaiming stereoscopic 3D reconstruction."""
    if not is_finite_number(projected_speed_kms):
        return CMEGeometryScreening(available=False)
    v_proj = float(projected_speed_kms)
    if not is_finite_number(longitude_deg):
        return CMEGeometryScreening(
            available=True,
            projected_speed_kms=v_proj,
            deprojected_speed_kms=None,
            earth_impact_likelihood="INDETERMINATE_NO_LONGITUDE",
        )
    lon = abs(float(longitude_deg))
    sin_lon = max(0.35, math.sin(math.radians(min(90.0, lon))))
    v_deproj = round(min(3500.0, v_proj / sin_lon), 1)
    ha = float(half_angle_deg) if is_finite_number(half_angle_deg) else 30.0
    if lon <= max(15.0, ha * 0.6):
        likelihood = "LIKELY_EARTH_DIRECTED"
    elif lon <= ha + 15.0:
        likelihood = "GLANCING_BLOW_POSSIBLE"
    else:
        likelihood = "UNLIKELY_EARTH_IMPACT"
    return CMEGeometryScreening(
        available=True,
        projected_speed_kms=v_proj,
        deprojected_speed_kms=v_deproj,
        source_longitude_deg=float(longitude_deg),
        earth_impact_likelihood=likelihood,
    )
