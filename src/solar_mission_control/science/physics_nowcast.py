"""Time-aligned L1-to-Earth physics nowcast and asset-specific watch layer (shadow-only)."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Sequence

from solar_mission_control.core.clock import ensure_utc, utcnow
from solar_mission_control.domain.telemetry import SolarWindData
from solar_mission_control.processing.finite_numbers import is_finite_number
from solar_mission_control.science.coupling import dynamic_pressure_npa, newell_coupling
from solar_mission_control.science.magnetopause import shue_magnetopause_standoff

L1_NOMINAL_DISTANCE_KM = 1_500_000.0


def propagate_l1_to_earth(
    latest_ts: Optional[datetime],
    speed_kms: Optional[float],
    *,
    reference_time: Optional[datetime] = None,
    stale_after_minutes: float = 30.0,
    distance_km: float = L1_NOMINAL_DISTANCE_KM,
) -> Dict[str, Any]:
    """Compute ballistic L1-to-Earth travel time and suppress arrival claims when L1 is stale."""
    ref = ensure_utc(reference_time) if reference_time is not None else utcnow()
    if latest_ts is None:
        return {
            "observed_at_l1_utc": None,
            "estimated_arrival_utc": None,
            "arrival_interval_utc": None,
            "lead_time_minutes": None,
            "data_freshness": "unavailable",
            "propagation_quality": "unavailable",
            "source_already_propagated": False,
            "distance_km": float(distance_km),
        }

    obs_dt = ensure_utc(latest_ts)
    age_min = (ref - obs_dt).total_seconds() / 60.0
    is_fresh = age_min <= float(stale_after_minutes) and age_min >= -5.0
    freshness = "fresh" if is_fresh else "stale"

    if not is_fresh or not is_finite_number(speed_kms) or float(speed_kms) < 150.0:
        return {
            "observed_at_l1_utc": obs_dt.isoformat(),
            "estimated_arrival_utc": None,
            "arrival_interval_utc": None,
            "lead_time_minutes": None,
            "data_freshness": freshness,
            "propagation_quality": "unavailable",
            "source_already_propagated": False,
            "distance_km": float(distance_km),
        }

    v = float(speed_kms)
    dt_sec = float(distance_km) / v
    dt_min = round(dt_sec / 60.0, 1)
    arrival_nom = obs_dt + timedelta(seconds=dt_sec)
    arrival_early = obs_dt + timedelta(seconds=0.80 * dt_sec)
    arrival_late = obs_dt + timedelta(seconds=1.20 * dt_sec)
    prop_qual = "nominal" if 250.0 <= v <= 1200.0 else "uncertain"

    return {
        "observed_at_l1_utc": obs_dt.isoformat(),
        "estimated_arrival_utc": arrival_nom.isoformat(),
        "arrival_interval_utc": {
            "early_utc": arrival_early.isoformat(),
            "nominal_utc": arrival_nom.isoformat(),
            "late_utc": arrival_late.isoformat(),
        },
        "lead_time_minutes": dt_min,
        "data_freshness": freshness,
        "propagation_quality": prop_qual,
        "source_already_propagated": False,
        "distance_km": float(distance_km),
    }


def compute_newell_driving_family(
    solar_wind: Sequence[SolarWindData],
    *,
    reference_time: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Compute Newell primary driving averages (5m/15m/60m), trend, and 6h accumulation."""
    ordered = sorted((s for s in solar_wind if s.timestamp is not None), key=lambda s: s.timestamp)
    pairs: List[tuple[datetime, float]] = []
    for row in ordered:
        nc = newell_coupling(row.speed, row.by if is_finite_number(row.by) else 0.0, row.bz)
        if nc is not None and is_finite_number(nc):
            pairs.append((ensure_utc(row.timestamp), float(nc)))

    if not pairs:
        return {
            "available": False,
            "primary_proxy": "newell_coupling",
            "instantaneous": None,
            "avg_5m": None,
            "avg_15m": None,
            "avg_60m": None,
            "trend": "unknown",
            "accumulated_6h": None,
        }

    ref_ts = ensure_utc(reference_time) if reference_time is not None else pairs[-1][0]
    latest_val = pairs[-1][1]

    def _window_avg(minutes: int) -> Optional[float]:
        cutoff = ref_ts - timedelta(minutes=minutes)
        vals = [val for ts, val in pairs if ts >= cutoff]
        return round(sum(vals) / len(vals), 1) if vals else None

    avg_5m = _window_avg(5)
    avg_15m = _window_avg(15)
    avg_60m = _window_avg(60)

    trend = "unknown"
    if avg_15m is not None and avg_60m is not None and avg_60m > 0.0:
        ratio = avg_15m / avg_60m
        if ratio >= 1.15:
            trend = "increasing"
        elif ratio <= 0.85:
            trend = "decreasing"
        else:
            trend = "stable"
    elif avg_15m is not None:
        trend = "stable"

    cutoff_6h = ref_ts - timedelta(hours=6)
    win_6h = [(ts, val) for ts, val in pairs if ts >= cutoff_6h]
    acc_6h = 0.0
    for idx, (ts, val) in enumerate(win_6h):
        if idx == 0:
            dt_h = (win_6h[1][0] - ts).total_seconds() / 3600.0 if len(win_6h) > 1 else 0.05
        else:
            dt_h = (ts - win_6h[idx - 1][0]).total_seconds() / 3600.0
        acc_6h += val * min(1.0, max(0.0, dt_h))

    return {
        "available": True,
        "primary_proxy": "newell_coupling",
        "instantaneous": round(latest_val, 1),
        "avg_5m": avg_5m,
        "avg_15m": avg_15m,
        "avg_60m": avg_60m,
        "trend": trend,
        "accumulated_6h": round(acc_6h, 1),
    }


def compute_magnetopause_watch(solar_wind: Sequence[SolarWindData]) -> Dict[str, Any]:
    """Compute trailing 6h subsolar magnetopause standoff minimum, compression rate, and duration <= 6.6 R_E."""
    ordered = sorted((s for s in solar_wind if s.timestamp is not None), key=lambda s: s.timestamp)
    if not ordered:
        return {"available": False, "subsolar_geo_screen_triggered": False}

    latest_ts = ensure_utc(ordered[-1].timestamp)
    cutoff_6h = latest_ts - timedelta(hours=6)
    r0_series: List[tuple[datetime, float]] = []
    for row in ordered:
        ts = ensure_utc(row.timestamp)
        if ts < cutoff_6h:
            continue
        pdyn = dynamic_pressure_npa(row.speed, row.density)
        mp = shue_magnetopause_standoff(pdyn, row.bz)
        if mp.available and mp.standoff_re is not None:
            r0_series.append((ts, float(mp.standoff_re)))

    if not r0_series:
        return {"available": False, "subsolar_geo_screen_triggered": False}

    curr_r0 = r0_series[-1][1]
    min_r0 = min(val for _, val in r0_series)
    dur_below_h = 0.0
    for idx, (ts, val) in enumerate(r0_series):
        if val <= 6.6:
            dt_h = (ts - r0_series[idx - 1][0]).total_seconds() / 3600.0 if idx > 0 else 0.05
            dur_below_h += min(1.0, max(0.0, dt_h))

    comp_rate = None
    if len(r0_series) >= 2:
        prev_ts, prev_r0 = r0_series[max(0, len(r0_series) - 6)]
        dt_h = (r0_series[-1][0] - prev_ts).total_seconds() / 3600.0
        if dt_h > 0.01:
            comp_rate = round((curr_r0 - prev_r0) / dt_h, 2)

    return {
        "available": True,
        "current_r0_re": round(curr_r0, 2),
        "min_r0_6h_re": round(min_r0, 2),
        "compression_rate_re_per_hr": comp_rate,
        "duration_below_6_6_hours": round(dur_below_h, 2),
        "subsolar_geo_screen_triggered": bool(curr_r0 <= 6.6 or min_r0 <= 6.6),
    }


def build_physics_nowcast_advisory(
    solar_wind: Sequence[SolarWindData],
    *,
    coupling: Dict[str, Any],
    magnetopause: Dict[str, Any],
    shock: Dict[str, Any],
    auroral: Dict[str, Any],
    xray_flux_long: Optional[float] = None,
    proton_10mev: Optional[float] = None,
    electron_2mev_pfu: Optional[float] = None,
    kp: Optional[float] = None,
    reference_time: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Assemble time-aligned L1->Earth shadow physics nowcast and asset-specific watch advisories."""
    ordered = sorted((s for s in solar_wind if s.timestamp is not None), key=lambda s: s.timestamp)
    latest_ts = ensure_utc(ordered[-1].timestamp) if ordered else None
    latest_speed = None
    for row in reversed(ordered):
        if is_finite_number(row.speed):
            latest_speed = float(row.speed)
            break

    propagation = propagate_l1_to_earth(latest_ts, latest_speed, reference_time=reference_time)
    driving = compute_newell_driving_family(ordered, reference_time=reference_time)
    mp_watch = compute_magnetopause_watch(ordered)

    fresh = propagation["data_freshness"] == "fresh"
    shock_detected = bool(shock.get("detected"))
    mp_triggered = bool(magnetopause.get("geosynchronous_compression")) or bool(mp_watch.get("subsolar_geo_screen_triggered"))
    boyle_kv = coupling.get("polar_cap_potential_kv")
    newell_now = driving.get("instantaneous")

    if not fresh:
        incoming = "unknown"
    elif shock_detected:
        incoming = "shock_candidate"
    elif mp_triggered:
        incoming = "compressed"
    elif is_finite_number(boyle_kv) and float(boyle_kv) >= 100.0 or (is_finite_number(newell_now) and float(newell_now) >= 15000.0):
        incoming = "strongly_coupled"
    elif is_finite_number(newell_now) and float(newell_now) >= 8000.0:
        incoming = "elevated_driving"
    else:
        incoming = "nominal"

    el_watch = bool(is_finite_number(electron_2mev_pfu) and float(electron_2mev_pfu) >= 1000.0)
    geo_level = "WATCH" if (mp_triggered or el_watch) else ("UNKNOWN" if not fresh else "NOMINAL")
    geo_parts: List[str] = []
    if mp_triggered:
        geo_parts.append(
            f"Subsolar compression screen triggered (r0={mp_watch.get('current_r0_re')} R_E <= 6.6 R_E); check spacecraft local time."
        )
    else:
        geo_parts.append(
            f"Subsolar compression screen not triggered (r0={magnetopause.get('standoff_re') or 'N/A'} R_E)."
            if fresh
            else "L1 feed stale/unavailable; fresh GEO compression watch suppressed."
        )
    if el_watch:
        geo_parts.append(
            f"Internal dielectric charging watch: GOES >=2 MeV electron flux = {float(electron_2mev_pfu):.0f} pfu (>= 1000 pfu)."
        )
    geo_msg = " ".join(geo_parts)

    dbz_dt = coupling.get("dbz_dt_nt_per_min") or 0.0
    grid_watch = bool(fresh and (shock_detected or incoming in ("strongly_coupled", "compressed") or float(dbz_dt) >= 1.0))
    grid_level = "WATCH" if grid_watch else ("UNKNOWN" if not fresh else "NOMINAL")
    grid_msg = (
        "Elevated upstream driving/shock candidate; local magnetometer & geoelectric conductivity models required for GIC impact."
        if grid_watch
        else (
            "No strong upstream convection or shock candidate detected."
            if fresh
            else "L1 feed stale/unavailable; upstream grid watch suppressed."
        )
    )

    xr_m_plus = bool(is_finite_number(xray_flux_long) and float(xray_flux_long) >= 1e-5)
    pr_s1_plus = bool(is_finite_number(proton_10mev) and float(proton_10mev) >= 10.0)
    hf_level = "WATCH" if (xr_m_plus or pr_s1_plus) else "NOMINAL"
    hf_msg = (
        "Anchored to GOES X-ray/proton thresholds (R1+/S1+ active)."
        if (xr_m_plus or pr_s1_plus)
        else "GOES X-ray & >=10 MeV proton feeds below R1/S1 thresholds (independent of solar-wind coupling)."
    )

    if not fresh:
        summary_sentence = "L1 telemetry is stale or unavailable; fresh Earth-arrival claims and upstream watches are suppressed."
    elif incoming == "nominal":
        summary_sentence = (
            "No compression or strong-convection threshold is triggered in the current L1 snapshot. "
            "No shock candidate is detected. Near-term confidence depends on telemetry freshness, propagation, and recent trends."
        )
    else:
        summary_sentence = (
            f"Incoming L1 state: {incoming.replace('_', ' ')} (driving trend: {driving.get('trend', 'unknown')}, "
            f"lead ~{propagation.get('lead_time_minutes')} min)."
        )

    return {
        "available": bool(ordered),
        "shadow_only": True,
        "excluded_from_operational_composite": True,
        "incoming_condition": incoming,
        "propagation": propagation,
        "driving_family": {
            **driving,
            "secondary_boyle_kv": boyle_kv,
            "secondary_akasofu_epsilon_gw": coupling.get("akasofu_epsilon_gw"),
        },
        "magnetopause_watch": mp_watch,
        "shock_candidate_watch": {
            "detected": shock_detected,
            "confidence": shock.get("candidate_confidence", "none"),
            "summary": shock.get("summary"),
            "arrival_interval_utc": propagation.get("arrival_interval_utc") if shock_detected else None,
        },
        "auroral_context": {
            "equatorward_geomag_lat_deg": auroral.get("equatorward_geomag_lat_deg"),
            "coordinate_frame": auroral.get("coordinate_frame", "geomagnetic_dipole_approx"),
            "uncertainty_deg": auroral.get("uncertainty_deg"),
            "kp_used": kp,
        },
        "asset_watches": {
            "geo_satellites": {"status": geo_level, "note": geo_msg},
            "power_grids_pipelines": {"status": grid_level, "note": grid_msg},
            "hf_aviation_radiation": {"status": hf_level, "note": hf_msg},
        },
        "summary_sentence": summary_sentence,
    }
