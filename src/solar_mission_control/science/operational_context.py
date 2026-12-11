"""Operational read synthesis, 2D heliographic AR disc geometry, GEO electron watch, moon phase & forecast audit."""

from __future__ import annotations

import math
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

from solar_mission_control.core.clock import ensure_utc
from solar_mission_control.processing.finite_numbers import is_finite_number
from solar_mission_control.processing.timestamps import parse_utc_timestamp

_SYNODIC_MONTH_DAYS = 29.53058867
_REF_NEW_MOON_UTC = datetime(2000, 1, 6, 18, 14, 0, tzinfo=timezone.utc)
_LOC_RE = re.compile(r"([NS])\s*(\d{1,2})\s*([EW])\s*(\d{1,3})", re.IGNORECASE)


def compute_moon_phase(ref_dt: datetime) -> Dict[str, Any]:
    """Compute analytical synodic lunar phase and aurora-viewing sky impact."""
    dt = ensure_utc(ref_dt)
    days_since = (dt - _REF_NEW_MOON_UTC).total_seconds() / 86400.0
    age = days_since % _SYNODIC_MONTH_DAYS
    frac = age / _SYNODIC_MONTH_DAYS
    illum_pct = int(round(50.0 * (1.0 - math.cos(2.0 * math.pi * frac))))

    if age < 1.85 or age >= (_SYNODIC_MONTH_DAYS - 1.85):
        name = "New Moon"
    elif age < 5.54:
        name = "Waxing Crescent"
    elif age < 9.23:
        name = "First Quarter"
    elif age < 12.92:
        name = "Waxing Gibbous"
    elif age < 16.61:
        name = "Full Moon"
    elif age < 20.30:
        name = "Waning Gibbous"
    elif age < 23.99:
        name = "Last Quarter"
    else:
        name = "Waning Crescent"

    if illum_pct <= 25:
        aurora_impact = "Dark sky (favorable for faint aurora)"
    elif illum_pct <= 65:
        aurora_impact = "Moderate moonlight"
    else:
        aurora_impact = "Bright moonlight (reduces faint aurora contrast)"

    return {
        "phase_name": name,
        "illumination_pct": max(0, min(100, illum_pct)),
        "age_days": round(age, 1),
        "aurora_viewing_impact": aurora_impact,
    }


def parse_heliographic_location(loc: str) -> Optional[Tuple[float, float]]:
    """Parse NOAA Stonyhurst heliographic string (e.g. 'S11W19') into (lat_deg, lon_deg; N+, W+)."""
    m = _LOC_RE.search(str(loc or ""))
    if not m:
        return None
    ns, lat_s, ew, lon_s = m.groups()
    lat = float(lat_s) * (1.0 if ns.upper() == "N" else -1.0)
    lon = float(lon_s) * (1.0 if ew.upper() == "W" else -1.0)
    if abs(lat) > 90.0 or abs(lon) > 90.0:
        return None
    return (lat, lon)


def _ar_risk_tier(region: Dict[str, Any]) -> str:
    mag = str(region.get("mag_class") or "").upper()
    m_prob = float(region.get("m_flare_probability") or 0.0)
    x_prob = float(region.get("x_flare_probability") or 0.0)
    if "D" in mag or x_prob >= 10.0 or m_prob >= 40.0:
        return "HIGH"
    if "G" in mag or m_prob >= 15.0:
        return "ELEVATED"
    if "B" in mag or m_prob >= 5.0:
        return "MODERATE"
    return "LOW"


def build_active_region_disc_data(active_regions: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Enrich NOAA active regions with Stonyhurst (lat, lon), limb geometry, and risk tier."""
    out: List[Dict[str, Any]] = []
    for r in active_regions:
        if not isinstance(r, dict):
            continue
        loc = str(r.get("location") or "").strip()
        parsed = parse_heliographic_location(loc)
        if parsed is None:
            continue
        lat, lon = parsed
        if lon >= 45.0:
            geom = "West Limb (SEP/HF risk, waning direct CME)"
        elif lon <= -45.0:
            geom = "East Limb (rotating onto disk)"
        else:
            geom = "Earth-Facing Central Disc"
        out.append({
            "region": r.get("region"),
            "location": loc,
            "lat_deg": round(lat, 1),
            "lon_deg": round(lon, 1),
            "area_msh": float(r["area"]) if is_finite_number(r.get("area")) else None,
            "mag_class": str(r.get("mag_class") or "").strip() or "Unclassified",
            "complexity": str(r.get("complexity") or "").strip(),
            "c_prob": float(r["c_flare_probability"]) if is_finite_number(r.get("c_flare_probability")) else None,
            "m_prob": float(r["m_flare_probability"]) if is_finite_number(r.get("m_flare_probability")) else None,
            "x_prob": float(r["x_flare_probability"]) if is_finite_number(r.get("x_flare_probability")) else None,
            "limb_geometry": geom,
            "risk_tier": _ar_risk_tier(r),
        })
    return out


def summarize_geo_electrons(
    electron_records: Sequence[Dict[str, Any]],
    ref_dt: datetime,
    *,
    max_age_seconds: int = 3600,
) -> Dict[str, Any]:
    """Summarize GOES >=2 MeV electron flux for GEO satellite dielectric-charging watch (context-only)."""
    now = ensure_utc(ref_dt)
    valid: List[Tuple[datetime, float, str]] = []
    for r in electron_records:
        if not isinstance(r, dict):
            continue
        ts = parse_utc_timestamp(r.get("timestamp"))
        fl = r.get("flux_2mev")
        if ts is not None and is_finite_number(fl) and float(fl) >= 0.0:
            valid.append((ensure_utc(ts), float(fl), str(r.get("satellite") or "GOES")))
    if not valid:
        return {
            "available": False,
            "context_only": True,
            "excluded_from_risk": True,
            "flux_2mev_pfu": None,
            "max_24h_pfu": None,
            "satellite": None,
            "observation_time": None,
            "fresh": False,
            "charging_watch": False,
            "charging_level": "UNAVAILABLE",
        }
    valid.sort(key=lambda x: x[0])
    latest_ts, latest_flux, sat = valid[-1]
    cutoff_24h = now - timedelta(hours=24)
    vals_24h = [fl for ts, fl, _ in valid if ts >= cutoff_24h] or [latest_flux]
    max_24h = max(vals_24h)
    age_s = max(0.0, (now - latest_ts).total_seconds())
    fresh = age_s <= float(max_age_seconds)
    watch = bool(latest_flux >= 1000.0)
    level = "HIGH" if latest_flux >= 10000.0 else ("ELEVATED" if watch else "NOMINAL")
    return {
        "available": True,
        "context_only": True,
        "excluded_from_risk": True,
        "flux_2mev_pfu": round(latest_flux, 1),
        "max_24h_pfu": round(max_24h, 1),
        "satellite": sat,
        "observation_time": latest_ts.isoformat(),
        "fresh": fresh,
        "charging_watch": watch,
        "charging_level": level,
    }


def summarize_quiet_day_context(
    events: Dict[str, Any],
    xray_flux: Optional[float],
    ref_dt: datetime,
) -> Dict[str, Any]:
    """Summarize Moon phase, last M/X flare, last G1+ geomagnetic storm, and D-layer HF status."""
    now = ensure_utc(ref_dt)
    flares = [f for f in (events.get("flares") or ()) if isinstance(f, dict)]
    mx_flares: List[Tuple[datetime, Dict[str, Any]]] = []
    for f in flares:
        cls = str(f.get("class_type") or "").strip().upper()
        if cls.startswith(("M", "X")):
            ts = parse_utc_timestamp(f.get("peak_time") or f.get("begin_time"))
            if ts is not None:
                mx_flares.append((ensure_utc(ts), f))
    last_mx = None
    if mx_flares:
        mx_flares.sort(key=lambda x: x[0])
        ts, f = mx_flares[-1]
        last_mx = {
            "class_type": str(f.get("class_type") or ""),
            "peak_time": ts.isoformat(),
            "active_region": f.get("active_region"),
        }

    storms = [s for s in (events.get("storms") or ()) if isinstance(s, dict)]
    gst_list: List[Tuple[datetime, Optional[float]]] = []
    for s in storms:
        ts = parse_utc_timestamp(s.get("start_time"))
        kp_val = s.get("max_kp")
        if ts is not None and (kp_val is None or float(kp_val) >= 4.5):
            gst_list.append((ensure_utc(ts), float(kp_val) if is_finite_number(kp_val) else None))
    last_storm = None
    if gst_list:
        gst_list.sort(key=lambda x: x[0])
        ts, kp_val = gst_list[-1]
        last_storm = {"start_time": ts.isoformat(), "max_kp": kp_val}

    hf_d_layer = (
        "ABSORPTION WATCH (R1+)"
        if is_finite_number(xray_flux) and float(xray_flux) >= 1e-5
        else "NORMAL"
    )
    return {
        "moon_phase": compute_moon_phase(now),
        "last_m_or_x_flare": last_mx,
        "last_g1_plus_storm": last_storm,
        "hf_d_layer_status": hf_d_layer,
    }


def build_forecast_vs_observed_audit(
    kp_records: Sequence[Any],
    kp_forecasts: Sequence[Any],
    probabilities: Sequence[Dict[str, Any]],
    events: Dict[str, Any],
    ref_dt: datetime,
) -> Dict[str, Any]:
    """Compare trailing 24h observed Kp & flares against NOAA forecast Kp & 1-day flare probabilities."""
    now = ensure_utc(ref_dt)
    cutoff_24h = now - timedelta(hours=24)

    obs_kp_24h = [
        float(k.kp)
        for k in kp_records
        if getattr(k, "timestamp", None) is not None
        and ensure_utc(k.timestamp) >= cutoff_24h
        and is_finite_number(getattr(k, "kp", None))
    ]
    fc_kp_vals = [
        float(p.value)
        for p in kp_forecasts
        if is_finite_number(getattr(p, "value", None))
    ]
    obs_max_kp = round(max(obs_kp_24h), 2) if obs_kp_24h else None
    fc_max_kp = round(max(fc_kp_vals), 2) if fc_kp_vals else None
    kp_delta = round(obs_max_kp - fc_max_kp, 2) if (obs_max_kp is not None and fc_max_kp is not None) else None

    counts = {"C": 0, "M": 0, "X": 0}
    for f in (events.get("flares") or ()):
        if not isinstance(f, dict):
            continue
        ts = parse_utc_timestamp(f.get("peak_time") or f.get("begin_time"))
        if ts is None or ensure_utc(ts) < cutoff_24h:
            continue
        cls = str(f.get("class_type") or "").strip().upper()
        if cls and cls[0] in counts:
            counts[cls[0]] += 1

    prob_row = dict(probabilities[0]) if probabilities else {}
    prob_1d = {
        "c": prob_row.get("c_class_1_day"),
        "m": prob_row.get("m_flare_1_day") or prob_row.get("m_class_1_day"),
        "x": prob_row.get("x_class_1_day"),
    }
    if obs_max_kp is not None and fc_max_kp is not None:
        summary = f"24h Obs Kp max {obs_max_kp:.1f} vs NOAA Fcst peak {fc_max_kp:.1f} (delta {kp_delta:+.2f})"
    elif obs_max_kp is not None:
        summary = f"24h Obs Kp max {obs_max_kp:.1f}; {counts['C']}C / {counts['M']}M / {counts['X']}X flares observed."
    else:
        summary = "Trailing 24h Kp comparison pending."

    return {
        "available": bool(obs_kp_24h or fc_kp_vals or probabilities),
        "observed_kp_24h_max": obs_max_kp,
        "forecast_kp_24h_max": fc_max_kp,
        "kp_delta": kp_delta,
        "observed_flares_24h": counts,
        "forecast_prob_1d": prob_1d,
        "summary": summary,
    }


def build_operational_read(
    *,
    measurements: Dict[str, Any],
    l1_source: Optional[str],
    l1_reason: Optional[str],
    ar_disc: Sequence[Dict[str, Any]],
    physics_nowcast: Dict[str, Any],
    cme_arrivals: Sequence[Dict[str, Any]],
    geo_electrons: Dict[str, Any],
    swpc_alerts_active: Sequence[Dict[str, Any]],
    risk: Any,
) -> Dict[str, Any]:
    """Synthesize a plain-English 3-5 line executive Operational Read for the top of Overview."""
    prop = physics_nowcast.get("propagation") or {}
    lead_min = prop.get("lead_time_minutes")
    sp_m = measurements.get("solar_wind_speed")
    bz_m = measurements.get("imf_bz")
    sp_val = getattr(sp_m, "value", None)
    bz_val = getattr(bz_m, "value", None)

    bullets: List[str] = []

    # 1. Solar disc & dominant AR geometry
    if ar_disc:
        top_ar = ar_disc[0]
        bullets.append(
            f"Solar disc: Dominant AR {top_ar['region']} ({top_ar['location']}, {top_ar['mag_class']}) — "
            f"{top_ar['limb_geometry']}."
        )
        dominant_ar = f"AR {top_ar['region']} ({top_ar['location']})"
    else:
        bullets.append("Solar disc: No numbered NOAA active regions currently mapped.")
        dominant_ar = None

    # 2. L1 solar wind propagation & failover provenance
    src_lbl = l1_source or "L1"
    failover_note = " [failover active]" if l1_reason and "failover" in str(l1_reason) else ""
    if is_finite_number(lead_min) and is_finite_number(sp_val):
        bz_txt = f"{float(bz_val):+.1f} nT" if is_finite_number(bz_val) else "N/A"
        bullets.append(
            f"L1→Earth transport: ~{float(lead_min):.0f} min lead from {src_lbl}{failover_note} "
            f"({float(sp_val):.0f} km/s, Bz {bz_txt})."
        )
    else:
        bullets.append(f"L1→Earth transport: {src_lbl}{failover_note} propagation lead unavailable/stale.")

    # 3. Earth-directed CME window
    upcoming = [
        c for c in cme_arrivals
        if isinstance(c, dict) and is_finite_number(c.get("hours_until_arrival")) and float(c["hours_until_arrival"]) >= -6.0
    ]
    if upcoming:
        nxt = min(upcoming, key=lambda c: float(c["hours_until_arrival"]))
        h_u = float(nxt["hours_until_arrival"])
        v_s = float(nxt["speed_kms"]) if is_finite_number(nxt.get("speed_kms")) else 0.0
        bullets.append(
            f"CME watch: {len(upcoming)} Earth-directed CME(s) in window; nearest ({v_s:.0f} km/s) ETA in {h_u:+.1f}h."
        )
    else:
        bullets.append("CME watch: No Earth-directed CME arrivals currently predicted in the screening window.")

    # 4. GEO electron charging watch or SWPC bulletins
    if geo_electrons.get("charging_watch"):
        bullets.append(
            f"GEO charging watch: GOES >=2 MeV electron flux elevated at {geo_electrons.get('flux_2mev_pfu')} pfu "
            f"(>=1000 pfu threshold)."
        )
    elif swpc_alerts_active:
        bullets.append(f"SWPC advisories: {len(swpc_alerts_active)} active NOAA SWPC bulletin(s) in effect.")

    lvl = str(getattr(risk, "level", "UNAVAILABLE"))
    sc = getattr(risk, "score", None)
    headline = (
        f"{lvl} ({round(float(sc))}/100) — " + (
            f"~{float(lead_min):.0f}m L1 lead ({src_lbl})" if is_finite_number(lead_min) else f"L1 {src_lbl}"
        )
        if getattr(risk, "available", False) and is_finite_number(sc)
        else f"UNAVAILABLE (fail-closed) — check required telemetry freshness"
    )
    return {
        "headline": headline,
        "bullets": bullets[:4],
        "l1_lead_minutes": lead_min,
        "l1_source": src_lbl,
        "dominant_ar": dominant_ar,
    }
