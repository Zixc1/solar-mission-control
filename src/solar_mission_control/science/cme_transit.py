"""Drag-Based Model (DBM) CME transit-time physics in consistent km/s & km^-1 units."""

from __future__ import annotations

import math

from solar_mission_control.core.constants import AU_KM

SUN_START_RADIUS_KM = 21.5 * 695_700.0  # 21.5 R_sun inner heliospheric boundary
PROPAGATION_DISTANCE_KM = AU_KM - SUN_START_RADIUS_KM


def dbm_transit_hours(
    v0_kms: float,
    ambient_wind_kms: float = 400.0,
    gamma_km_inv: float = 0.2e-7,
    distance_km: float = PROPAGATION_DISTANCE_KM,
) -> float:
    """Analytical Vrsnak et al. (2013) Drag-Based Model transit time from 21.5 R_sun to 1 AU.

    All velocities are strictly in km/s and ``gamma_km_inv`` is in km^-1.
    """
    v0 = max(150.0, float(v0_kms))
    w = max(200.0, float(ambient_wind_kms))
    dv = v0 - w
    if abs(dv) < 1.0 or gamma_km_inv <= 0.0:
        return (distance_km / v0) / 3600.0

    sign = 1.0 if dv > 0 else -1.0
    g = abs(gamma_km_inv)
    # Solve R(t) = w*t + (sign/g) * ln(1 + sign*g*dv*t) = distance_km via Newton/bisection
    lo = 1.0
    hi = distance_km / min(v0, w) * 2.0
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        arg = 1.0 + sign * g * dv * mid
        if arg <= 1e-9:
            hi = mid
            continue
        r_mid = w * mid + (sign / g) * math.log(arg)
        if r_mid < distance_km:
            lo = mid
        else:
            hi = mid
    return (0.5 * (lo + hi)) / 3600.0


def dbm_radius_au(
    t_hours: float,
    v0_kms: float,
    ambient_wind_kms: float = 400.0,
    gamma_km_inv: float = 0.2e-7,
) -> float:
    """Analytical Vrsnak et al. (2013) Drag-Based Model heliocentric distance in AU at ``t_hours``."""
    t_s = float(t_hours) * 3600.0
    if t_s <= 0.0:
        return SUN_START_RADIUS_KM / AU_KM

    v0 = max(150.0, float(v0_kms))
    w = max(200.0, float(ambient_wind_kms))
    dv = v0 - w
    if abs(dv) < 1.0 or gamma_km_inv <= 0.0:
        r_km = SUN_START_RADIUS_KM + v0 * t_s
        return r_km / AU_KM

    sign = 1.0 if dv > 0 else -1.0
    g = abs(gamma_km_inv)
    arg = max(1e-9, 1.0 + sign * g * dv * t_s)
    r_km = SUN_START_RADIUS_KM + w * t_s + (sign / g) * math.log(arg)
    return max(SUN_START_RADIUS_KM / AU_KM, r_km / AU_KM)
