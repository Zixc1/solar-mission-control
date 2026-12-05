"""Empirical equatorward auroral oval boundary screening from Kp."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Dict, Optional

from solar_mission_control.processing.finite_numbers import is_finite_number


@dataclass(frozen=True)
class AuroralScreening:
    available: bool
    equatorward_geomag_lat_deg: Optional[float] = None
    visibility_band: str = "UNAVAILABLE"
    coordinate_frame: str = "geomagnetic_dipole_approx"
    uncertainty_deg: Optional[float] = None
    experimental_note: str = "Empirical Kp screening (Starkov/Feldstein approximation)"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def estimate_auroral_boundary(kp: Optional[float]) -> AuroralScreening:
    """Estimate equatorward geomagnetic latitude of aurora from Kp (returns unavailable if Kp missing)."""
    if not is_finite_number(kp):
        return AuroralScreening(available=False)
    k = max(0.0, min(9.0, float(kp)))
    lat = round(max(42.0, 66.5 - 2.2 * k), 1)
    if k >= 7.0:
        band = "Mid-latitude / Continental visible"
    elif k >= 5.0:
        band = "High-mid latitude (geomagnetic storm)"
    elif k >= 3.0:
        band = "Sub-auroral / High-latitude"
    else:
        band = "Polar / Auroral oval only"
    return AuroralScreening(
        available=True,
        equatorward_geomag_lat_deg=lat,
        visibility_band=band,
        coordinate_frame="geomagnetic_dipole_approx",
        uncertainty_deg=2.5,
    )
