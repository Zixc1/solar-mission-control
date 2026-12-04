"""STEREO-A spacecraft separation geometry & single-viewpoint CME geometry-based speed estimate helpers."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import math
from typing import Any, Dict, Optional

from solar_mission_control.core.clock import ensure_utc, utcnow
from solar_mission_control.domain.solar_events import CME
from solar_mission_control.processing.finite_numbers import is_finite_number
from solar_mission_control.science.cme_transit import dbm_transit_hours


@dataclass(frozen=True)
class StereoGeometry:
    separation_angle_deg: float
    heliocentric_distance_au: float = 0.96
    note: str = "Geometry-only projection screening (not multi-viewpoint stereoscopic reconstruction)"


def compute_projection_factor(separation_angle_deg: float, cme_longitude_deg: float) -> float:
    """Return sin(angle) plane-of-sky projection factor bounded away from zero."""
    theta = math.radians(abs(separation_angle_deg - cme_longitude_deg))
    return max(0.25, abs(math.sin(theta)))


def estimate_stereo_a_separation_deg(when: Optional[datetime] = None) -> float:
    """Estimate STEREO-A Earth separation angle in HEE longitude (degrees) since Aug 2023 conjunction."""
    stamp = ensure_utc(when) if when is not None else utcnow()
    conjunction_epoch = datetime(2023, 8, 12, 0, 0, tzinfo=timezone.utc)
    years_since = (stamp - conjunction_epoch).total_seconds() / (365.25 * 86400.0)
    sep = (years_since * 22.14) % 360.0
    return sep if sep <= 180.0 else sep - 360.0


def estimate_cme_geometry_speed(
    cme: CME,
    *,
    ambient_wind_kms: float = 400.0,
) -> Optional[Dict[str, Any]]:
    """Single-viewpoint geometry-based CME speed estimate & transit ETA screening (not multi-spacecraft stereoscopic reconstruction)."""
    if not is_finite_number(cme.speed_kms) or float(cme.speed_kms or 0.0) <= 0.0:
        return None
    v_pos = float(cme.speed_kms)
    lon_deg = float(cme.longitude_deg) if is_finite_number(cme.longitude_deg) else 0.0
    lat_deg = float(cme.latitude_deg) if is_finite_number(cme.latitude_deg) else 0.0
    half_angle = max(15.0, min(90.0, float(cme.half_angle_deg) if is_finite_number(cme.half_angle_deg) else 35.0))
    sep_deg = estimate_stereo_a_separation_deg(cme.start_time)

    central_angle_rad = math.radians(math.hypot(lon_deg, lat_deg))
    half_rad = math.radians(half_angle)
    stereo_view_angle_rad = math.radians(abs(sep_deg - lon_deg))
    projection_factor = max(0.62, min(1.0, math.sin(central_angle_rad) * 0.65 + math.sin(half_rad) * 0.72))
    if abs(lon_deg) <= 45.0 and math.sin(stereo_view_angle_rad) >= 0.35:
        v_geom = v_pos / projection_factor
    else:
        v_geom = max(v_pos, v_pos / max(0.75, math.cos(math.radians(min(40.0, abs(lon_deg))))))
    v_geom = min(3500.0, round(v_geom, 1))

    eta_pos_dt = (
        ensure_utc(cme.estimated_arrival)
        if cme.estimated_arrival is not None
        else (ensure_utc(cme.start_time) + timedelta(hours=dbm_transit_hours(v_pos, ambient_wind_kms=ambient_wind_kms)) if cme.start_time else None)
    )
    eta_geom_dt = (
        ensure_utc(cme.start_time) + timedelta(hours=dbm_transit_hours(v_geom, ambient_wind_kms=ambient_wind_kms))
        if cme.start_time
        else None
    )
    eta_shift_hours = round((eta_geom_dt - eta_pos_dt).total_seconds() / 3600.0, 1) if (eta_pos_dt and eta_geom_dt) else None
    eta_geom_iso = eta_geom_dt.isoformat() if eta_geom_dt else None
    return {
        "activity_id": cme.activity_id,
        "start_time_utc": ensure_utc(cme.start_time).isoformat() if cme.start_time else None,
        "is_earth_directed": bool(cme.is_earth_directed),
        "source_lon_deg": round(lon_deg, 1),
        "source_lat_deg": round(lat_deg, 1),
        "half_angle_deg": round(half_angle, 1),
        "stereo_a_separation_deg": round(sep_deg, 1),
        "v_pos_kms": round(v_pos, 1),
        "geometry_speed_estimate_kms": v_geom,
        "v_3d_deprojected_kms": v_geom,
        "projection_bias_kms": round(v_geom - v_pos, 1),
        "eta_pos_utc": eta_pos_dt.isoformat() if eta_pos_dt else None,
        "eta_geometry_utc": eta_geom_iso,
        "eta_3d_utc": eta_geom_iso,
        "eta_shift_hours": eta_shift_hours,
        "method": "stereo_a_geometry_screening",
    }


deproject_cme_stereoscopic = estimate_cme_geometry_speed
