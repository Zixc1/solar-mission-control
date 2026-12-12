"""Pure-NumPy HUXt 2D upwind solar wind & ConeCME propagation solver (context-only).

Implements the Heliospheric Upwind eXtrapolation with time dependence (HUXt)
inviscid Burgers + residual coronal acceleration formulation and ConeCME injection
following:
  Barnard, L., & Owens, M. (2022). HUXt—An open source, computationally efficient
  reduced-physics solar wind model, written in Python. Frontiers in Physics, 10:1005621.
  https://doi.org/10.3389/fphy.2022.1005621
  Repository: https://github.com/University-of-Reading-Space-Science/HUXt (MIT License)
Building on Riley & Lionello (2011) and Owens et al. (2020).

Strictly context-only: never alters operational risk weights.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from solar_mission_control.core.clock import ensure_utc, utcnow
from solar_mission_control.processing.finite_numbers import is_finite_number
from solar_mission_control.processing.timestamps import parse_utc_timestamp

RSUN_KM = 695_700.0
INNER_BOUNDARY_RSUN = 30.0  # r_min (Barnard & Owens 2022 default)
OUTER_BOUNDARY_RSUN = 240.0  # r_max (Barnard & Owens 2022 default)
EARTH_RSUN = 215.0  # ~1.00 AU
DEFAULT_DR_RSUN = 1.5  # 141 radial nodes from 30 to 240 R_sun
DEFAULT_N_LON = 128  # 2.8125 deg longitudinal resolution
ALPHA_ACC = 0.15  # Residual coronal acceleration factor
R_H_RSUN = 50.0  # Residual acceleration scale height (R_sun)
T_SIDEREAL_DAYS = 25.38
OMEGA_SIDEREAL_RAD_S = (2.0 * math.pi) / (T_SIDEREAL_DAYS * 86400.0)
T_SYNODIC_DAYS = 27.2753
OMEGA_SYNODIC_RAD_S = (2.0 * math.pi) / (T_SYNODIC_DAYS * 86400.0)
DONKI_CME_INIT_RSUN = 21.5

HUXT_CREDITS: Dict[str, str] = {
    "name": "HUXt (Heliospheric Upwind eXtrapolation with time dependence)",
    "authors": "Luke Barnard & Mathew Owens (2022)",
    "paper": "HUXt—An open source, computationally efficient reduced-physics solar wind model, written in Python, Frontiers in Physics 10:1005621",
    "doi": "10.3389/fphy.2022.1005621",
    "paper_url": "https://www.frontiersin.org/journals/physics/articles/10.3389/fphy.2022.1005621/full",
    "repository": "https://github.com/University-of-Reading-Space-Science/HUXt",
    "license": "MIT License",
}


@dataclass(frozen=True)
class ConeCME:
    """Barnard & Owens (2022) spherical ConeCME perturbation at the 30 R_sun inner boundary."""

    activity_id: str
    t_launch_hours: float
    longitude_deg: float
    latitude_deg: float
    width_deg: float
    v_kms: float
    thickness_rsun: float = 5.0
    start_time_utc: Optional[str] = None


def _extract_observations(solar_wind_series: Sequence[Any]) -> List[Tuple[Optional[datetime], float]]:
    obs: List[Tuple[Optional[datetime], float]] = []
    for row in solar_wind_series:
        if isinstance(row, dict):
            val = row.get("speed")
            ts_raw = row.get("timestamp")
        else:
            val = getattr(row, "speed", None)
            ts_raw = getattr(row, "timestamp", None)
        if is_finite_number(val):
            v = float(val)
            if 180.0 <= v <= 1800.0:
                dt = parse_utc_timestamp(ts_raw) if ts_raw is not None else None
                obs.append((ensure_utc(dt) if dt is not None else None, v))
    return obs


def _normalize_cmes(
    cmes: Optional[Sequence[Any]],
    reference_time: datetime,
    max_lead_hours: int,
) -> List[ConeCME]:
    if not cmes:
        return []
    out: List[ConeCME] = []
    for raw in cmes:
        if isinstance(raw, ConeCME):
            if -120.0 <= raw.t_launch_hours <= float(max_lead_hours):
                out.append(raw)
            continue
        if not isinstance(raw, dict):
            continue
        sp = raw.get("speed_kms") if raw.get("speed_kms") is not None else raw.get("v_kms")
        if not is_finite_number(sp) or float(sp) <= 0.0:
            continue
        v_cme = float(np.clip(float(sp), 250.0, 3500.0))
        start_dt = parse_utc_timestamp(raw.get("start_time"))
        if start_dt is not None:
            dt_hours = (ensure_utc(start_dt) - reference_time).total_seconds() / 3600.0
            prop_to_30_h = ((INNER_BOUNDARY_RSUN - DONKI_CME_INIT_RSUN) * RSUN_KM / v_cme) / 3600.0
            t_launch_h = dt_hours + prop_to_30_h
            start_iso = ensure_utc(start_dt).isoformat()
        elif is_finite_number(raw.get("t_launch_hours")):
            t_launch_h = float(raw["t_launch_hours"])
            start_iso = None
        else:
            continue
        if t_launch_h < -120.0 or t_launch_h > float(max_lead_hours):
            continue
        half_ang = float(raw["half_angle_deg"]) if is_finite_number(raw.get("half_angle_deg")) else 30.0
        width_deg = float(raw["width_deg"]) if is_finite_number(raw.get("width_deg")) else 2.0 * half_ang
        lon_deg = float(raw["longitude_deg"]) if is_finite_number(raw.get("longitude_deg")) else 0.0
        lat_deg = float(raw["latitude_deg"]) if is_finite_number(raw.get("latitude_deg")) else 0.0
        thick_rs = float(raw["thickness_rsun"]) if is_finite_number(raw.get("thickness_rsun")) else 5.0
        out.append(
            ConeCME(
                activity_id=str(raw.get("activity_id") or start_iso or f"CME-{len(out)+1}"),
                t_launch_hours=t_launch_h,
                longitude_deg=lon_deg,
                latitude_deg=lat_deg,
                width_deg=float(np.clip(width_deg, 10.0, 170.0)),
                v_kms=v_cme,
                thickness_rsun=max(1.0, thick_rs),
                start_time_utc=start_iso,
            )
        )
    out.sort(key=lambda c: c.t_launch_hours)
    return out[:6]


def _build_synodic_inner_boundary(
    obs: Sequence[Tuple[Optional[datetime], float]],
    now: datetime,
    n_lon: int,
    acc_1au: float,
) -> Tuple[np.ndarray, float, float]:
    """Back-map observed L1 speeds onto the 30 R_sun HEE ring (0 = Earth, + = West/past)."""
    speeds = [v for _, v in obs]
    v_now = float(speeds[-1])
    v_mean = float(np.mean(speeds))
    lon_idx = np.arange(n_lon, dtype=float)

    timed = [(dt, v) for dt, v in obs if dt is not None and dt <= now]
    if len(timed) >= 2 and (max(dt for dt, _ in timed) - min(dt for dt, _ in timed)).total_seconds() >= 1800.0:
        bin_sums = np.zeros(n_lon, dtype=float)
        bin_counts = np.zeros(n_lon, dtype=float)
        for dt, v in timed:
            dt_past_s = (now - dt).total_seconds()
            if dt_past_s > T_SYNODIC_DAYS * 86400.0:
                continue
            lon_rad = (OMEGA_SYNODIC_RAD_S * dt_past_s) % (2.0 * math.pi)
            b_idx = int(round((lon_rad / (2.0 * math.pi)) * n_lon)) % n_lon
            bin_sums[b_idx] += v
            bin_counts[b_idx] += 1.0
        pop = bin_counts > 0.0
        if np.sum(pop) >= 2:
            pop_idx = lon_idx[pop]
            pop_vals = bin_sums[pop] / bin_counts[pop]
            mapped_1au = np.interp(lon_idx, pop_idx, pop_vals, period=n_lon)
        elif np.sum(pop) == 1:
            mapped_1au = np.full(n_lon, float(bin_sums[pop][0] / bin_counts[pop][0]), dtype=float)
        else:
            mapped_1au = np.full(n_lon, v_mean, dtype=float)
    else:
        recent = np.asarray(speeds[-min(len(speeds), 720):], dtype=float)
        sample_bins = np.linspace(0, len(recent) - 1, n_lon)
        mapped_1au = np.interp(sample_bins, np.arange(len(recent)), recent[::-1])

    # Circular 3-point smoothing while anchoring sub-Earth longitude 0 to current L1 speed
    kernel = np.array([0.2, 0.6, 0.2], dtype=float)
    padded = np.r_[mapped_1au[-1], mapped_1au, mapped_1au[0]]
    smoothed_1au = np.convolve(padded, kernel, mode="valid")
    smoothed_1au[0] = v_now

    v0_ring = np.clip(smoothed_1au / acc_1au, 200.0, 1400.0)
    return v0_ring, v_now, v_mean


def _precompute_cme_masks(
    cmes: Sequence[ConeCME],
    n_lon: int,
) -> List[Tuple[ConeCME, float, np.ndarray, np.ndarray]]:
    """Compute spherical ConeCME ecliptic cross-section durations across HEE longitudes."""
    phi_deg = ((np.arange(n_lon, dtype=float) * (360.0 / n_lon) + 180.0) % 360.0) - 180.0
    prepared: List[Tuple[ConeCME, float, np.ndarray, np.ndarray]] = []
    for cme in cmes:
        w_half = max(5.0, min(85.0, cme.width_deg / 2.0))
        if abs(cme.latitude_deg) >= w_half:
            continue
        ecl_half = math.sqrt(max(0.0, w_half * w_half - cme.latitude_deg * cme.latitude_deg))
        dphi = np.abs(((phi_deg - cme.longitude_deg + 180.0) % 360.0) - 180.0)
        hit = dphi <= ecl_half
        if not np.any(hit):
            continue
        r_cone = min(25.0, max(2.0, INNER_BOUNDARY_RSUN * math.tan(math.radians(min(ecl_half, 60.0)))))
        chord_rsun = np.zeros(n_lon, dtype=float)
        chord_rsun[hit] = cme.thickness_rsun + 2.0 * r_cone * np.sqrt(
            np.maximum(0.0, 1.0 - (dphi[hit] / max(ecl_half, 1.0e-3)) ** 2)
        )
        dur_s = (chord_rsun * RSUN_KM) / cme.v_kms
        t_launch_s = cme.t_launch_hours * 3600.0
        prepared.append((cme, t_launch_s, hit, dur_s))
    return prepared


def run_huxt_solar_wind(
    solar_wind_series: Sequence[Any],
    *,
    reference_time: Optional[datetime] = None,
    cmes: Optional[Sequence[Any]] = None,
    n_r: int = 141,
    n_lon: int = DEFAULT_N_LON,
    forecast_hours: Sequence[int] = (0, 6, 12, 24, 36, 48, 72, 96, 120),
) -> Dict[str, Any]:
    """Run Barnard & Owens (2022) 2D HUXt upwind solar wind & ConeCME propagation (30 -> 240 R_sun)."""
    obs = _extract_observations(solar_wind_series)
    if not obs:
        return {
            "available": False,
            "context_only": True,
            "excluded_from_risk": True,
            "reason": "No valid L1 solar wind speed observations",
            "credits": dict(HUXT_CREDITS),
        }

    now = ensure_utc(reference_time) if reference_time is not None else utcnow()
    r_rsun = np.linspace(INNER_BOUNDARY_RSUN, OUTER_BOUNDARY_RSUN, int(n_r))
    dr_rsun = float(r_rsun[1] - r_rsun[0])
    dr_km = dr_rsun * RSUN_KM
    earth_idx = int(np.argmin(np.abs(r_rsun - EARTH_RSUN)))

    acc_factor = 1.0 + ALPHA_ACC * (1.0 - np.exp(-(r_rsun - INNER_BOUNDARY_RSUN) / R_H_RSUN))
    acc_1au = float(acc_factor[earth_idx])

    v0_ring, v_now, v_mean = _build_synodic_inner_boundary(obs, now, int(n_lon), acc_1au)
    v_grid = np.clip(np.outer(v0_ring, acc_factor), 200.0, 1600.0)

    max_h = max(int(h) for h in forecast_hours) if forecast_hours else 120
    active_cmes = _normalize_cmes(cmes, now, max_h)
    prepared_cmes = _precompute_cme_masks(active_cmes, int(n_lon))
    n_cme = len(prepared_cmes)
    cme_tracers = np.zeros((n_cme, int(n_lon), int(n_r)), dtype=float) if n_cme else None

    # Barnard & Owens (2022) spin-up: 1.5x slowest domain transit time, clamped to [-144h, 0h]
    t_slow_transit_s = ((OUTER_BOUNDARY_RSUN - INNER_BOUNDARY_RSUN) * RSUN_KM) / max(float(np.min(v0_ring)), 250.0)
    t_spinup_s = min(144.0 * 3600.0, 1.5 * t_slow_transit_s)
    if prepared_cmes:
        earliest_cme_s = min(item[1] for item in prepared_cmes)
        if earliest_cme_s < -t_spinup_s:
            t_spinup_s = min(144.0 * 3600.0, abs(earliest_cme_s) + 3600.0)

    d_acc_dr = ALPHA_ACC * np.exp(-(r_rsun[1:] - INNER_BOUNDARY_RSUN) / R_H_RSUN) / (R_H_RSUN * RSUN_KM)
    lon_idx = np.arange(int(n_lon), dtype=float)
    dlon_rad = (2.0 * math.pi) / int(n_lon)

    targets_sorted = sorted(set(int(h) for h in forecast_hours))
    forecast_map: Dict[int, float] = {0: round(v_now, 1)}
    next_target_pos = 1 if (targets_sorted and targets_sorted[0] == 0) else 0
    ring_1au_now: Optional[List[float]] = None

    cme_arrivals_state: List[Optional[Dict[str, Any]]] = [None] * n_cme

    t_s = -t_spinup_s
    t_end_s = float(max_h) * 3600.0
    while t_s < t_end_s:
        v_max_curr = max(float(np.max(v_grid)), 400.0)
        dt_s = min(1200.0, (0.45 * dr_km) / v_max_curr)
        if t_s < 0.0 and t_s + dt_s > 0.0:
            dt_s = -t_s
        t_next = t_s + dt_s

        # Ambient inner boundary rotates in Earth-fixed HEE frame
        rot_shift = (OMEGA_SYNODIC_RAD_S * t_next) / dlon_rad
        v_amb_0 = np.interp((lon_idx - rot_shift) % int(n_lon), lon_idx, v0_ring, period=int(n_lon))
        v_grid[:, 0] = v_amb_0

        # Apply active ConeCME boundary perturbations
        if cme_tracers is not None:
            cme_tracers[:, :, 0] = 0.0
            for k, (cme_obj, t_launch_s, hit_mask, dur_s) in enumerate(prepared_cmes):
                active_mask = hit_mask & (t_next >= t_launch_s) & (t_next <= t_launch_s + dur_s)
                if np.any(active_mask):
                    v_grid[active_mask, 0] = np.maximum(v_grid[active_mask, 0], cme_obj.v_kms)
                    cme_tracers[k, active_mask, 0] = 1.0

        # Upwind Burgers step + residual ambient coronal acceleration
        v_curr = v_grid[:, 1:]
        v_prev = v_grid[:, :-1]
        dv_adv = -v_curr * ((v_curr - v_prev) / dr_km) * dt_s
        dv_acc = (v_amb_0[:, None] * d_acc_dr[None, :]) * v_curr * dt_s
        v_grid[:, 1:] = np.clip(v_curr + dv_adv + dv_acc, 200.0, 3500.0)

        if cme_tracers is not None:
            cme_tracers[:, :, 1:] = np.clip(
                cme_tracers[:, :, 1:]
                - (v_curr[None, :, :] * (dt_s / dr_km)) * (cme_tracers[:, :, 1:] - cme_tracers[:, :, :-1]),
                0.0,
                1.0,
            )
            for k, (cme_obj, t_launch_s, _, _) in enumerate(prepared_cmes):
                if cme_tracers[k, 0, earth_idx] >= 0.15:
                    v_earth_now = float(v_grid[0, earth_idx])
                    st = cme_arrivals_state[k]
                    if st is None:
                        eta_dt = now + timedelta(seconds=t_next)
                        cme_arrivals_state[k] = {
                            "activity_id": cme_obj.activity_id,
                            "huxt_eta_utc": eta_dt.isoformat(),
                            "lead_hours": round(t_next / 3600.0, 1),
                            "transit_hours": round((t_next - t_launch_s) / 3600.0, 1),
                            "huxt_peak_speed_kms": round(v_earth_now, 1),
                            "initial_speed_kms": round(cme_obj.v_kms, 1),
                            "longitude_deg": round(cme_obj.longitude_deg, 1),
                            "width_deg": round(cme_obj.width_deg, 1),
                        }
                    else:
                        st["huxt_peak_speed_kms"] = max(st["huxt_peak_speed_kms"], round(v_earth_now, 1))

        t_s = t_next
        if ring_1au_now is None and t_s >= 0.0:
            sample_lons = np.arange(36, dtype=float) * (float(n_lon) / 36.0)
            ring_vals = np.interp(sample_lons, lon_idx, v_grid[:, earth_idx], period=int(n_lon))
            ring_1au_now = [round(float(val), 1) for val in ring_vals]

        while next_target_pos < len(targets_sorted):
            h_lead = targets_sorted[next_target_pos]
            if t_s + 1.0e-6 < float(h_lead) * 3600.0:
                break
            if h_lead == 0:
                forecast_map[0] = round(v_now, 1)
            else:
                forecast_map[h_lead] = round(float(v_grid[0, earth_idx]), 1)
            next_target_pos += 1

    if ring_1au_now is None:
        sample_lons = np.arange(36, dtype=float) * (float(n_lon) / 36.0)
        ring_vals = np.interp(sample_lons, lon_idx, v_grid[:, earth_idx], period=int(n_lon))
        ring_1au_now = [round(float(val), 1) for val in ring_vals]

    forecast_series = [
        {
            "lead_hours": int(h),
            "timestamp_utc": (now + timedelta(hours=int(h))).isoformat(),
            "speed_kms": float(forecast_map.get(int(h), round(v_now, 1))),
        }
        for h in targets_sorted
    ]
    fc_speeds = [pt["speed_kms"] for pt in forecast_series]

    # Stream Interaction Region (SIR/CIR) screening: >= 80 km/s rise over any 6-36h forecast window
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

    cme_arrivals_huxt = [st for st in cme_arrivals_state if st is not None]

    return {
        "available": True,
        "context_only": True,
        "excluded_from_risk": True,
        "model": "HUXt-2D Upwind + ConeCME (Barnard & Owens 2022)",
        "huxt_package_installed": huxt_pkg_installed,
        "boundary_source": "L1 solar-wind synodic Carrington back-mapping (30 R_sun)",
        "inner_boundary_rsun": INNER_BOUNDARY_RSUN,
        "outer_boundary_rsun": OUTER_BOUNDARY_RSUN,
        "radial_grid_dr_rsun": round(dr_rsun, 2),
        "n_lon": int(n_lon),
        "alpha_acc": ALPHA_ACC,
        "r_h_rsun": R_H_RSUN,
        "earth_speed_now_kms": round(v_now, 1),
        "mean_ambient_wind_kms": round(v_mean, 1),
        "speed_min_kms": round(min(fc_speeds), 1),
        "speed_max_kms": round(max(fc_speeds), 1),
        "stream_interaction_detected": sir_detected,
        "cme_count_injected": len(prepared_cmes),
        "cme_arrivals_huxt": cme_arrivals_huxt,
        "forecast_series": forecast_series,
        "ecliptic_ring_speeds_kms": ring_1au_now,
        "credits": dict(HUXT_CREDITS),
    }
