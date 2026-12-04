"""Peak-preserving interactive chart series extractor for all 13 analytical plots."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from solar_mission_control.config.models import RiskConfig
from solar_mission_control.domain.assessments import RiskAssessment
from solar_mission_control.domain.forecasts import ExternalForecastPoint
from solar_mission_control.domain.telemetry import DstObservation, KpObservation, ProtonData, SolarWindData, XRayData
from solar_mission_control.processing.finite_numbers import is_finite_number
from solar_mission_control.processing.timestamps import ensure_utc, parse_utc_timestamp
from solar_mission_control.science.auroral_screening import estimate_auroral_boundary
from solar_mission_control.science.coupling import newell_coupling
from solar_mission_control.visualization.plots.cme import _extract_cme_point


def _round_opt(val: Any, digits: int = 3) -> Optional[float]:
    if not is_finite_number(val):
        return None
    f = float(val)
    if abs(f) < 1e-4 or abs(f) >= 1e5:
        return float(f"{f:.4g}")
    return round(f, digits)


def _pos_opt(val: Any) -> Optional[float]:
    if not is_finite_number(val):
        return None
    f = float(val)
    if f <= 0.0:
        return None
    return float(f"{f:.4g}")


def _downsample_peak_preserving(
    items: Sequence[Any],
    max_points: int,
    key_value_fn: Callable[[Any], Optional[float]],
) -> List[Any]:
    """Subsample chronologically ordered sequence while keeping first, last, and bucket min/max peaks."""
    n = len(items)
    if n <= max_points or max_points < 6:
        return list(items)

    keep_indices = {0, n - 1}
    interior_start = 1
    interior_end = n - 1
    span = interior_end - interior_start
    n_buckets = max(1, (max_points - 2) // 2)
    step = span / n_buckets

    for b in range(n_buckets):
        lo = interior_start + int(b * step)
        hi = min(interior_end, interior_start + int((b + 1) * step))
        if hi <= lo:
            continue
        min_idx: Optional[int] = None
        max_idx: Optional[int] = None
        min_val: Optional[float] = None
        max_val: Optional[float] = None
        for idx in range(lo, hi):
            v = key_value_fn(items[idx])
            if v is None:
                continue
            if min_val is None or v < min_val:
                min_val = v
                min_idx = idx
            if max_val is None or v > max_val:
                max_val = v
                max_idx = idx
        if min_idx is not None:
            keep_indices.add(min_idx)
        if max_idx is not None:
            keep_indices.add(max_idx)
        if min_idx is None and max_idx is None:
            keep_indices.add(lo)

    return [items[i] for i in sorted(keep_indices)]


def _timeline_row(row: Dict[str, Any]) -> Dict[str, Any]:
    comps = row.get("components") or {}
    return {
        "t": row.get("timestamp"),
        "composite": _round_opt(row.get("overall_risk"), 2),
        "xray": _round_opt(comps.get("xray"), 2),
        "protons": _round_opt(comps.get("protons"), 2),
        "geomagnetic": _round_opt(comps.get("geomagnetic"), 2),
        "solar_wind": _round_opt(comps.get("solar_wind"), 2),
    }


def _linear_fit(xs: List[float], ys: List[float]) -> Optional[Dict[str, float]]:
    if len(xs) < 3:
        return None
    x_mean = sum(xs) / len(xs)
    y_mean = sum(ys) / len(ys)
    sxx = sum((x - x_mean) ** 2 for x in xs)
    if sxx <= 0.0:
        return None
    sxy = sum((x - x_mean) * (y - y_mean) for x, y in zip(xs, ys))
    slope = sxy / sxx
    intercept = y_mean - slope * x_mean
    tot = sum((y - y_mean) ** 2 for y in ys)
    res = sum((y - (slope * x + intercept)) ** 2 for x, y in zip(xs, ys))
    r2 = 1.0 - (res / tot) if tot > 0.0 else 0.0
    return {
        "slope": round(slope, 6),
        "intercept": round(intercept, 4),
        "r2": round(r2, 3),
        "x0": round(min(xs), 1),
        "x1": round(max(xs), 1),
    }


def build_interactive_chart_series(
    *,
    xray: Sequence[XRayData],
    protons: Sequence[ProtonData],
    solar_wind: Sequence[SolarWindData],
    kp: Sequence[KpObservation],
    kp_forecasts: Sequence[ExternalForecastPoint],
    dst: Sequence[DstObservation],
    timeline: Sequence[Dict[str, Any]],
    f107_rows: Sequence[Dict[str, Any]],
    active_regions: Sequence[Dict[str, Any]],
    events: Dict[str, Any],
    cme_arrivals: Sequence[Dict[str, Any]],
    risk: RiskAssessment | Dict[str, Any],
    risk_cfg: RiskConfig,
    trend_info: Dict[str, Any],
    max_points: int = 240,
) -> Dict[str, Any]:
    """Build exact, real-value series payload for client-side interactive hover curves."""
    hist_tl = [r for r in timeline if r.get("kind", "historical") == "historical"]
    fc_tl = [r for r in timeline if r.get("kind") == "forecast"]
    hist_trimmed = _downsample_peak_preserving(
        hist_tl,
        max_points,
        lambda r: float(r["overall_risk"]) if is_finite_number(r.get("overall_risk")) else None,
    )

    # 24h Risk Trend window
    parsed_hist: List[Tuple[datetime, Dict[str, Any]]] = []
    for row in hist_tl:
        dt = parse_utc_timestamp(row.get("timestamp"))
        if dt is not None:
            parsed_hist.append((dt, row))
    if parsed_hist:
        cutoff = max(t for t, _ in parsed_hist) - timedelta(hours=24)
        trend_win = [row for t, row in parsed_hist if t >= cutoff]
    else:
        trend_win = []

    # Geomagnetic (Kp obs + forecast + Dst)
    kp_sorted = sorted(kp, key=lambda k: k.timestamp)
    kp_fc_pts: List[Tuple[datetime, float]] = []
    for pt in kp_forecasts:
        dt = parse_utc_timestamp(pt.target_start)
        if dt is not None and is_finite_number(pt.value):
            kp_fc_pts.append((dt, float(pt.value)))
    kp_fc_pts.sort(key=lambda item: item[0])
    dst_sorted = sorted(dst, key=lambda d: d.timestamp)
    dst_trimmed = _downsample_peak_preserving(
        dst_sorted,
        max_points,
        lambda d: float(d.dst) if is_finite_number(d.dst) else None,
    )

    # Auroral Boundary
    aur_obs = []
    for k in kp_sorted:
        if is_finite_number(k.kp):
            lat = estimate_auroral_boundary(float(k.kp)).equatorward_geomag_lat_deg
            if lat is not None:
                aur_obs.append({"t": ensure_utc(k.timestamp).isoformat(), "lat": round(float(lat), 2), "kp": round(float(k.kp), 2)})
    aur_fc = []
    for dt, val in kp_fc_pts:
        lat = estimate_auroral_boundary(val).equatorward_geomag_lat_deg
        if lat is not None:
            aur_fc.append({"t": ensure_utc(dt).isoformat(), "lat": round(float(lat), 2), "kp": round(float(val), 2)})

    # L1 Solar Wind Stack (downsample peak-preserving on speed + bz signal)
    sw_sorted = sorted(solar_wind, key=lambda r: r.timestamp)
    sw_trimmed = _downsample_peak_preserving(
        sw_sorted,
        max_points,
        lambda r: (
            float(r.speed) + abs(float(r.bz)) * 12.0
            if is_finite_number(r.speed) and is_finite_number(r.bz)
            else (float(r.speed) if is_finite_number(r.speed) else None)
        ),
    )
    sw_newells = []
    for r in sw_trimmed:
        c = newell_coupling(r.speed, r.by if is_finite_number(r.by) else 0.0, r.bz)
        sw_newells.append(_round_opt(c, 1))

    # GOES X-Ray Flux
    xr_sorted = sorted(xray, key=lambda r: r.timestamp)
    xr_trimmed = _downsample_peak_preserving(
        xr_sorted,
        max_points,
        lambda r: float(r.flux_long) if is_finite_number(r.flux_long) and r.flux_long > 0 else None,
    )

    # GOES Protons
    pr_sorted = sorted(protons, key=lambda r: r.timestamp)
    pr_trimmed = _downsample_peak_preserving(
        pr_sorted,
        max_points,
        lambda r: float(r.flux_10mev) if is_finite_number(r.flux_10mev) and r.flux_10mev > 0 else None,
    )

    # NOAA Active Regions (deduped top 12 matching plot_active_regions)
    latest_ar: Dict[str, Dict[str, Any]] = {}
    for r in active_regions or ():
        reg = r.get("region")
        if not reg:
            continue
        k = str(reg)
        prev = latest_ar.get(k)
        if prev is None or str(r.get("observed_date") or "") >= str(prev.get("observed_date") or ""):
            latest_ar[k] = r
    deduped_ar = list(latest_ar.values())
    has_ar_probs = any(
        is_finite_number(r.get("m_flare_probability")) or is_finite_number(r.get("c_flare_probability"))
        for r in deduped_ar
    )
    if has_ar_probs:
        ar_top = sorted(
            deduped_ar,
            key=lambda r: (
                -(float(r["m_flare_probability"]) if is_finite_number(r.get("m_flare_probability")) else 0.0),
                -(float(r["x_flare_probability"]) if is_finite_number(r.get("x_flare_probability")) else 0.0),
                -(float(r["area"]) if is_finite_number(r.get("area")) else 0.0),
            ),
        )[:12]
    else:
        ar_top = sorted(
            [r for r in deduped_ar if is_finite_number(r.get("area"))],
            key=lambda r: float(r["area"]),
            reverse=True,
        )[:10]

    # CMEs
    cme_items: List[Dict[str, Any]] = []
    for raw_c in events.get("cmes") or ():
        parsed = _extract_cme_point(raw_c)
        if parsed is None:
            continue
        dt, sp, earth, _sz, eta = parsed
        ha = raw_c.get("half_angle_deg") if isinstance(raw_c, dict) else getattr(raw_c, "half_angle_deg", None)
        note = raw_c.get("note") if isinstance(raw_c, dict) else getattr(raw_c, "note", "")
        act_id = raw_c.get("activity_id") if isinstance(raw_c, dict) else getattr(raw_c, "activity_id", "")
        note_clean = " ".join(str(note or "").split())
        if len(note_clean) > 160:
            cut = note_clean.rfind(" ", 0, 161)
            note_clean = f"{note_clean[:cut if cut >= 80 else 160].rstrip(' ,;:-')}..."
        cme_items.append({
            "t": ensure_utc(dt).isoformat(),
            "speed": round(sp, 1),
            "half_angle": round(float(ha), 1) if is_finite_number(ha) and float(ha) > 0 else 22.0,
            "earth_directed": bool(earth),
            "eta": ensure_utc(eta).isoformat() if eta is not None else None,
            "id": str(act_id or ""),
            "note": note_clean,
        })

    # CME Arrival Windows & Speed vs Transit
    arrival_items: List[Dict[str, Any]] = []
    transit_pts: List[Dict[str, Any]] = []
    for idx, item in enumerate((cme_arrivals or ())[:8], 1):
        if is_finite_number(item.get("speed_kms")) and item.get("start_time") and item.get("eta_utc"):
            geom_sp = (
                item.get("geometry_speed_estimate_kms")
                if is_finite_number(item.get("geometry_speed_estimate_kms"))
                else item.get("v_3d_deprojected_kms")
            )
            arrival_items.append({
                "idx": idx,
                "start_time": item.get("start_time"),
                "speed_kms": round(float(item["speed_kms"]), 1),
                "geometry_speed_estimate_kms": _round_opt(geom_sp, 1),
                "eta_utc": item.get("eta_utc"),
                "lower_utc": item.get("lower_utc"),
                "upper_utc": item.get("upper_utc"),
                "uncertainty_hours": float(item.get("uncertainty_hours") or 10.0),
                "method": str(item.get("method") or "Screening"),
            })
        if is_finite_number(item.get("speed_kms")) and is_finite_number(item.get("transit_hours")):
            transit_pts.append({
                "idx": idx,
                "speed_kms": round(float(item["speed_kms"]), 1),
                "transit_hours": round(float(item["transit_hours"]), 2),
                "start_time": item.get("start_time"),
            })
    transit_fit = _linear_fit(
        [p["speed_kms"] for p in transit_pts],
        [p["transit_hours"] for p in transit_pts],
    )

    # F10.7 Solar Radio Flux
    f107_items: List[Dict[str, Any]] = []
    import re as _re
    for r in f107_rows or ():
        flux = r.get("flux")
        if not is_finite_number(flux):
            continue
        tag = r.get("timestamp") or r.get("time_tag")
        dt = parse_utc_timestamp(f"{tag}-01" if isinstance(tag, str) and _re.fullmatch(r"\d{4}-\d{2}", tag) else tag)
        if dt is None:
            continue
        f107_items.append({
            "t": ensure_utc(dt).isoformat(),
            "flux": round(float(flux), 1),
            "smoothed_13m": _round_opt(r.get("smoothed_13m"), 1),
        })
    f107_items.sort(key=lambda it: it["t"])
    f107_trimmed = _downsample_peak_preserving(f107_items, max_points, lambda it: it["flux"])

    # Overview (72h flares + component breakdown)
    flare_counts = {"A": 0, "B": 0, "C": 0, "M": 0, "X": 0}
    for f in events.get("flares") or ():
        if isinstance(f, dict):
            cls = str(f.get("class_type") or "").strip().upper()
            if cls and cls[0] in flare_counts:
                flare_counts[cls[0]] += 1
    r_dict = risk.to_dict() if isinstance(risk, RiskAssessment) else dict(risk)
    comp = r_dict.get("component_assessments") or {}
    comp_rows = [
        {"name": "X-ray", "key": "xray", "score": _round_opt((comp.get("xray") or {}).get("score"), 1), "weight": round(risk_cfg.xray_weight, 2)},
        {"name": "Protons", "key": "protons", "score": _round_opt((comp.get("protons") or {}).get("score"), 1), "weight": round(risk_cfg.proton_weight, 2)},
        {"name": "Geomagnetic", "key": "kp", "score": _round_opt((comp.get("kp") or {}).get("score"), 1), "weight": round(risk_cfg.geomagnetic_weight, 2)},
        {"name": "Solar wind", "key": "solar_wind", "score": _round_opt((comp.get("solar_wind") or {}).get("score"), 1), "weight": round(risk_cfg.solar_wind_weight, 2)},
    ]

    return {
        "risk_timeline": {
            "historical": [_timeline_row(r) for r in hist_trimmed],
            "forecast": [_timeline_row(r) for r in fc_tl],
        },
        "risk_trend": {
            "points": [_timeline_row(r) for r in _downsample_peak_preserving(
                trend_win,
                160,
                lambda r: float(r["overall_risk"]) if is_finite_number(r.get("overall_risk")) else None,
            )],
            "trend": trend_info,
        },
        "geomagnetic": {
            "kp_obs": [{"t": ensure_utc(k.timestamp).isoformat(), "v": round(float(k.kp), 2)} for k in kp_sorted if is_finite_number(k.kp)],
            "kp_fc": [{"t": ensure_utc(dt).isoformat(), "v": round(float(v), 2)} for dt, v in kp_fc_pts],
            "dst": [{"t": ensure_utc(d.timestamp).isoformat(), "v": round(float(d.dst), 1)} for d in dst_trimmed if is_finite_number(d.dst)],
        },
        "auroral_boundary": {
            "obs": aur_obs,
            "fc": aur_fc,
        },
        "solar_wind": {
            "source": sw_sorted[-1].source if sw_sorted else "L1",
            "t": [ensure_utc(r.timestamp).isoformat() for r in sw_trimmed],
            "speed": [_round_opt(r.speed, 1) for r in sw_trimmed],
            "density": [_round_opt(r.density, 2) if is_finite_number(r.density) and float(r.density) >= 0 else None for r in sw_trimmed],
            "temperature": [_pos_opt(r.temperature) for r in sw_trimmed],
            "bt": [_round_opt(r.bt, 2) for r in sw_trimmed],
            "bz": [_round_opt(r.bz, 2) for r in sw_trimmed],
            "newell": sw_newells,
        },
        "xray": {
            "t": [ensure_utc(r.timestamp).isoformat() for r in xr_trimmed],
            "long": [_pos_opt(r.flux_long) for r in xr_trimmed],
            "short": [_pos_opt(r.flux_short) for r in xr_trimmed],
        },
        "protons": {
            "t": [ensure_utc(r.timestamp).isoformat() for r in pr_trimmed],
            "p10": [_pos_opt(r.flux_10mev) for r in pr_trimmed],
            "p50": [_pos_opt(r.flux_50mev) for r in pr_trimmed],
            "p100": [_pos_opt(r.flux_100mev) for r in pr_trimmed],
        },
        "active_regions": {
            "has_probs": has_ar_probs,
            "items": [
                {
                    "region": str(r.get("region")),
                    "location": str(r.get("location") or ""),
                    "area": _round_opt(r.get("area"), 0),
                    "mag_class": str(r.get("mag_class") or ""),
                    "c": _round_opt(r.get("c_flare_probability"), 1),
                    "m": _round_opt(r.get("m_flare_probability"), 1),
                    "x": _round_opt(r.get("x_flare_probability"), 1),
                }
                for r in ar_top
            ],
        },
        "cmes": {"items": cme_items},
        "cme_arrival_windows": {"items": arrival_items},
        "cme_speed_transit": {"points": transit_pts, "fit": transit_fit},
        "f107": {"items": f107_trimmed},
        "overview": {
            "flare_counts": flare_counts,
            "components": comp_rows,
            "overall": _round_opt(r_dict.get("score"), 1),
            "obs_only": _round_opt(r_dict.get("observations_only_score"), 1),
            "forecast": _round_opt(r_dict.get("forecast_component_score"), 1),
            "level": str(r_dict.get("level") or "UNAVAILABLE"),
        },
    }
