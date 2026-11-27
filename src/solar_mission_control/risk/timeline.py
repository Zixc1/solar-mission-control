"""Historical risk timeline builder preserving missing components as None (partial=True)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence

from solar_mission_control.config.models import RiskConfig
from solar_mission_control.domain.telemetry import KpObservation, ProtonData, SolarWindData, XRayData
from solar_mission_control.processing.alignment import floor_to_hour
from solar_mission_control.processing.finite_numbers import is_finite_number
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
) -> List[Dict[str, Any]]:
    """Build hourly risk timeline; missing historical components stay None (never 0)."""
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
        kp_v = _nearest_value(kp_map, hr, 10800)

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
            "overall_risk": overall,
            "level": score_to_risk_level(overall),
            "partial": partial,
            "missing_components": missing,
            "components": components,
        })
    return timeline
