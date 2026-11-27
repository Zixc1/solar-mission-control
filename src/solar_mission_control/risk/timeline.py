"""Historical + forecast risk timeline builder preserving missing components as None (partial=True)."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Sequence

from solar_mission_control.config.models import RiskConfig
from solar_mission_control.core.clock import ensure_utc, utcnow
from solar_mission_control.domain.forecasts import ExternalForecastPoint
from solar_mission_control.domain.telemetry import KpObservation, ProtonData, SolarWindData, XRayData
from solar_mission_control.processing.alignment import floor_to_hour
from solar_mission_control.processing.finite_numbers import is_finite_number
from solar_mission_control.processing.timestamps import parse_utc_timestamp
from solar_mission_control.risk.blending import score_to_risk_level


def _nearest_value(series: Dict[datetime, float], target: datetime, max_gap_seconds: float) -> Optional[float]:
    if not series:
        return None
    best_dt, best_val = min(
        series.items(),
        key=lambda item: abs((item[0] - target).total_seconds()),
    )
    if abs((best_dt - target).total_seconds()) <= max_gap_seconds:
        return best_val
    return None


def build_risk_timeline(
    xray: Sequence[XRayData],
    protons: Sequence[ProtonData],
    solar_wind: Sequence[SolarWindData],
    kp: Sequence[KpObservation],
    risk_cfg: RiskConfig,
    *,
    kp_forecasts: Sequence[ExternalForecastPoint] = (),
    probabilities: Sequence[Dict[str, Any]] = (),
    hours_forward: int = 48,
    step_hours: int = 3,
    reference_time: Optional[datetime] = None,
) -> List[Dict[str, Any]]:
    """Build hourly risk timeline + forecast extension; missing components stay None (never 0)."""
    import math

    xr_map = {floor_to_hour(x.timestamp): float(x.flux_long) for x in xray if is_finite_number(x.flux_long) and x.flux_long > 0}
    pr_map = {floor_to_hour(p.timestamp): float(p.flux_10mev) for p in protons if is_finite_number(p.flux_10mev) and p.flux_10mev >= 0}
    sw_speed_map = {floor_to_hour(s.timestamp): float(s.speed) for s in solar_wind if is_finite_number(s.speed)}
    sw_bz_map = {floor_to_hour(s.timestamp): float(s.bz) for s in solar_wind if is_finite_number(s.bz)}
    kp_map = {floor_to_hour(k.timestamp): float(k.kp) for k in kp if is_finite_number(k.kp)}

    hours = sorted(set(xr_map) | set(pr_map) | set(sw_speed_map) | set(kp_map))
    timeline: List[Dict[str, Any]] = []
    for hr in hours:
        xr_v = _nearest_value(xr_map, hr, 3600)
        pr_v = _nearest_value(pr_map, hr, 3600)
        sp_v = _nearest_value(sw_speed_map, hr, 3600)
        bz_v = _nearest_value(sw_bz_map, hr, 3600)
        kp_v = _nearest_value(kp_map, hr, 18000)

        xr_s = round(max(0.0, min(100.0, (math.log10(xr_v) + 7.2) * 24.0)), 1) if xr_v is not None else None
        pr_s = round(max(5.0, min(100.0, 20.0 * math.log10(max(1.0, pr_v)) + 15.0)), 1) if pr_v is not None else None
        kp_s = round(min(100.0, (kp_v / 9.0) * 100.0), 1) if kp_v is not None else None
        sw_s = (
            round(min(100.0, max(0.0, min(50.0, (sp_v - 350.0) / 11.0)) + (max(0.0, min(50.0, (-bz_v) * 2.5)) if bz_v < 0 else 0.0)), 1)
            if (sp_v is not None and bz_v is not None)
            else None
        )

        components = {"xray": xr_s, "protons": pr_s, "geomagnetic": kp_s, "solar_wind": sw_s}
        missing = [k for k, v in components.items() if v is None]
        partial = bool(missing)
        if not partial:
            overall = round(
                risk_cfg.xray_weight * float(xr_s)  # type: ignore[arg-type]
                + risk_cfg.proton_weight * float(pr_s)  # type: ignore[arg-type]
                + risk_cfg.geomagnetic_weight * float(kp_s)  # type: ignore[arg-type]
                + risk_cfg.solar_wind_weight * float(sw_s),  # type: ignore[arg-type]
                1,
            )
        else:
            overall = None

        timeline.append({
            "timestamp": hr.isoformat(),
            "kind": "historical",
            "overall_risk": overall,
            "level": score_to_risk_level(overall),
            "partial": partial,
            "missing_components": missing,
            "components": components,
        })

    if (kp_forecasts or probabilities) and hours_forward > 0 and step_hours > 0:
        anchor = (
            floor_to_hour(ensure_utc(reference_time))
            if reference_time is not None
            else (hours[-1] if hours else floor_to_hour(utcnow()))
        )
        m_prob: Optional[float] = None
        x_prob: Optional[float] = None
        if probabilities:
            p0 = probabilities[0]
            if is_finite_number(p0.get("m_class_1_day")):
                m_prob = float(p0["m_class_1_day"])
            if is_finite_number(p0.get("x_class_1_day")):
                x_prob = float(p0["x_class_1_day"])
        flare_screen: Optional[float] = (
            round(min(100.0, 0.6 * (m_prob or 0.0) + 1.0 * (x_prob or 0.0)), 1)
            if (m_prob is not None or x_prob is not None)
            else None
        )
        fc_kp_map: Dict[datetime, float] = {}
        for pt in kp_forecasts:
            dt = parse_utc_timestamp(pt.target_start)
            if dt is not None and is_finite_number(pt.value):
                fc_kp_map[dt] = max(0.0, min(9.0, float(pt.value)))

        for step in range(1, int(hours_forward // step_hours) + 1):
            ts = anchor + timedelta(hours=step * step_hours)
            kp_val = _nearest_value(fc_kp_map, ts, step_hours * 3600 * 1.6)
            g_score = round(min(100.0, (kp_val / 9.0) * 100.0), 1) if kp_val is not None else None
            known = [v for v in (flare_screen, g_score) if v is not None]
            fc_overall = round(sum(known) / len(known), 1) if known else None
            comps = {"xray": flare_screen, "protons": None, "geomagnetic": g_score, "solar_wind": None}
            timeline.append({
                "timestamp": ts.isoformat(),
                "kind": "forecast",
                "overall_risk": fc_overall,
                "level": score_to_risk_level(fc_overall),
                "partial": True,
                "missing_components": [k for k, v in comps.items() if v is None],
                "components": comps,
            })

    return timeline


def compute_risk_trend_24h(timeline: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Compute 24h composite risk trend slope & summary over complete historical points (v5.8)."""
    hist = [
        row for row in timeline
        if row.get("kind", "historical") == "historical" and is_finite_number(row.get("overall_risk"))
    ]
    if not hist:
        return {"label": "INSUFFICIENT DATA", "slope": None, "minimum": None, "maximum": None, "current": None, "point_count": 0}
    last_ts = parse_utc_timestamp(hist[-1].get("timestamp"))
    if last_ts is not None:
        cutoff = last_ts - timedelta(hours=24)
        window = [r for r in hist if (parse_utc_timestamp(r.get("timestamp")) or last_ts) >= cutoff]
    else:
        window = hist[-24:]
    vals = [float(r["overall_risk"]) for r in window]
    if len(vals) < 3:
        return {
            "label": "INSUFFICIENT DATA",
            "slope": None,
            "minimum": round(min(vals), 1) if vals else None,
            "maximum": round(max(vals), 1) if vals else None,
            "current": round(vals[-1], 1) if vals else None,
            "point_count": len(vals),
        }
    try:
        import numpy as np
        x = np.arange(len(vals), dtype=float)
        y = np.array(vals, dtype=float)
        slope = float(np.polyfit(x, y, 1)[0]) if np.ptp(y) > 0 else 0.0
    except Exception:
        slope = (vals[-1] - vals[0]) / max(1, len(vals) - 1)
    label = "RISING" if slope > 0.6 else ("FALLING" if slope < -0.6 else "STABLE")
    return {
        "label": label,
        "slope": round(slope, 3),
        "minimum": round(min(vals), 1),
        "maximum": round(max(vals), 1),
        "current": round(vals[-1], 1),
        "point_count": len(vals),
    }
