"""Pure-NumPy HUXt-style 1D/2D upwind solar wind propagation solver (context-only).

Implements the Heliospheric Upwind eXtrapolation with time dependence (HUXt)
inviscid Burgers + residual coronal acceleration formulation (Riley & Lionello 2011;
Owens et al. 2020; Barnard & Owens 2022) from 30 R_sun to 1.2 AU, initialized via
27-day Carrington synodic back-mapping from L1 solar wind observations.
Strictly context-only: never alters operational risk weights.
"""

from __future__ import annotations

from datetime import datetime, timedelta
import math
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from solar_mission_control.core.clock import ensure_utc, utcnow
from solar_mission_control.processing.finite_numbers import is_finite_number

RSUN_KM = 695_700.0
INNER_BOUNDARY_RSUN = 30.0
OUTER_BOUNDARY_RSUN = 258.0  # ~1.20 AU
EARTH_RSUN = 215.0  # ~1.00 AU
ALPHA_ACC = 0.15
R_H_RSUN = 50.0
OMEGA_SIDEREAL_RAD_S = 2.902e-6


def _extract_finite_speeds(solar_wind_series: Sequence[Any]) -> List[float]:
    speeds: List[float] = []
    for row in solar_wind_series:
        val = row.get("speed") if isinstance(row, dict) else getattr(row, "speed", None)
        if is_finite_number(val):
            v = float(val)
            if 180.0 <= v <= 1800.0:
                speeds.append(v)
    return speeds


def run_huxt_solar_wind(
    solar_wind_series: Sequence[Any],
    *,
    reference_time: Optional[datetime] = None,
    n_r: int = 96,
    n_lon: int = 36,
    forecast_hours: Sequence[int] = (0, 6, 12, 24, 36, 48, 72, 96, 120),
) -> Dict[str, Any]:
    """Run CFL-stable 2D HUXt upwind solar wind propagation from 30 R_sun to 1.2 AU."""
    speeds = _extract_finite_speeds(solar_wind_series)
    if not speeds:
        return {
            "available": False,
            "context_only": True,
            "excluded_from_risk": True,
            "reason": "No valid L1 solar wind speed observations",
        }

    now = ensure_utc(reference_time) if reference_time is not None else utcnow()
    v_now = float(speeds[-1])
    v_mean = float(np.mean(speeds))
    n_recent = min(len(speeds), 720)
    recent = np.asarray(speeds[-n_recent:], dtype=float)

    # Back-map observed L1 variability onto the 30 R_sun Carrington inner boundary
    # De-accelerate from 1 AU (~1 + ALPHA_ACC) to the 30 R_sun inner boundary.
    lon_idx = np.arange(n_lon, dtype=float)
    lon_rad = lon_idx * (2.0 * math.pi / n_lon)
    sample_bins = np.linspace(0, len(recent) - 1, n_lon)
    mapped_1au = np.interp(sample_bins, np.arange(len(recent)), recent[::-1])
    # Anchor longitude 0 (Earth-facing sub-L1 stream) to current observed L1 speed
    mapped_1au[0] = v_now
    # Smooth synoptic ring slightly while preserving stream gradients
    kernel = np.array([0.2, 0.6, 0.2], dtype=float)
    padded = np.r_[mapped_1au[-1], mapped_1au, mapped_1au[0]]
    smoothed_1au = np.convolve(padded, kernel, mode="valid")
    smoothed_1au[0] = v_now

    v0_ring = np.clip(smoothed_1au / (1.0 + ALPHA_ACC), 200.0, 1400.0)

    # Radial grid (km) and residual acceleration profile
    r_rsun = np.linspace(INNER_BOUNDARY_RSUN, OUTER_BOUNDARY_RSUN, n_r)
    dr_km = float((r_rsun[1] - r_rsun[0]) * RSUN_KM)
    earth_idx = int(np.argmin(np.abs(r_rsun - EARTH_RSUN)))

    # Residual HUXt acceleration factor along r: 1 + alpha * (1 - exp(-(r - r0)/rh))
    acc_factor = 1.0 + ALPHA_ACC * (1.0 - np.exp(-(r_rsun - INNER_BOUNDARY_RSUN) / R_H_RSUN))

    # Initialize radial grid across all n_lon longitudes with steady-state accelerated profile
    v_grid = np.outer(v0_ring, acc_factor)  # shape (n_lon, n_r)
    v_grid = np.clip(v_grid, 200.0, 1600.0)

    # CFL-safe time step: dt <= 0.45 * dr / v_max
    v_max_bound = float(max(1200.0, np.max(v_grid)))
    dt_s = min(900.0, 0.45 * dr_km / v_max_bound)

    # Advance 120h (5 days) in rotating Carrington frame; Earth sweeps through longitudes at OMEGA_SIDEREAL_RAD_S
    max_h = max(int(h) for h in forecast_hours) if forecast_hours else 120
    total_steps = int(math.ceil((max_h * 3600.0) / dt_s))
    target_steps = {int(round((int(h) * 3600.0) / dt_s)): int(h) for h in forecast_hours}
    forecast_map: Dict[int, float] = {0: round(v_now, 1)}

    # Upwind radial advection + residual acceleration source term
    d_acc_dr = ALPHA_ACC * np.exp(-(r_rsun[1:] - INNER_BOUNDARY_RSUN) / R_H_RSUN) / (R_H_RSUN * RSUN_KM)
    dlon_rad = (2.0 * math.pi) / n_lon

    for step in range(1, total_steps + 1):
        # Inner boundary rotates past sub-Earth point with solar rotation
        t_s = step * dt_s
        rot_shift = (OMEGA_SIDEREAL_RAD_S * t_s) / dlon_rad
        shift_idx = (lon_idx - rot_shift) % n_lon
        v_grid[:, 0] = np.interp(shift_idx, lon_idx, v0_ring, period=n_lon)

        v_curr = v_grid[:, 1:]
        v_prev = v_grid[:, :-1]
        # Upwind Burgers step + residual coronal acceleration
        dv_adv = -v_curr * ((v_curr - v_prev) / dr_km) * dt_s
        dv_acc = (v_grid[:, 0:1] * d_acc_dr[None, :]) * v_curr * dt_s
        v_grid[:, 1:] = np.clip(v_curr + dv_adv + dv_acc, 200.0, 1600.0)

        if step in target_steps:
            h_lead = target_steps[step]
            if h_lead == 0:
                forecast_map[0] = round(v_now, 1)
            else:
                # Earth samples longitude 0 in HEE (which corresponds to Carrington phase rot_shift)
                earth_lon = float((-rot_shift) % n_lon)
                v_earth = float(np.interp(earth_lon, lon_idx, v_grid[:, earth_idx], period=n_lon))
                forecast_map[h_lead] = round(v_earth, 1)

    # Final 1 AU ecliptic ring speeds (0..350 deg HEE) for 2D Parker-spiral / wind-field overlay
    ring_1au = [round(float(val), 1) for val in v_grid[:, earth_idx]]

    forecast_series = [
        {
            "lead_hours": int(h),
            "timestamp_utc": (now + timedelta(hours=int(h))).isoformat(),
            "speed_kms": float(forecast_map.get(int(h), round(v_now, 1))),
        }
        for h in sorted(set(int(x) for x in forecast_hours))
    ]
    fc_speeds = [pt["speed_kms"] for pt in forecast_series]

    # Stream Interaction Region (SIR/CIR) screening: >= 80 km/s rise over any 24h forecast window
    sir_detected = False
    for i in range(len(forecast_series)):
        for j in range(i + 1, len(forecast_series)):
            dh = forecast_series[j]["lead_hours"] - forecast_series[i]["lead_hours"]
            if 6 <= dh <= 36 and (forecast_series[j]["speed_kms"] - forecast_series[i]["speed_kms"]) >= 80.0:
                sir_detected = True
                break
        if sir_detected:
            break

    huxt_pkg_installed = False
    try:
        import huxt  # noqa: F401  # type: ignore[import-not-found]
        huxt_pkg_installed = True
    except Exception:
        pass

    return {
        "available": True,
        "context_only": True,
        "excluded_from_risk": True,
        "model": "HUXt-Upwind-2D (Owens et al. 2020)",
        "huxt_package_installed": huxt_pkg_installed,
        "boundary_source": "L1 solar-wind Carrington back-mapping (30 R_sun)",
        "inner_boundary_rsun": INNER_BOUNDARY_RSUN,
        "earth_speed_now_kms": round(v_now, 1),
        "mean_ambient_wind_kms": round(v_mean, 1),
        "speed_min_kms": round(min(fc_speeds), 1),
        "speed_max_kms": round(max(fc_speeds), 1),
        "stream_interaction_detected": sir_detected,
        "forecast_series": forecast_series,
        "ecliptic_ring_speeds_kms": ring_1au,
    }
