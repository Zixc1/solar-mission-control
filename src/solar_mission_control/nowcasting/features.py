"""Hourly nowcasting feature extraction with explicit feature_available_at timestamps."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Sequence

from solar_mission_control.domain.telemetry import DstObservation, KpObservation, SolarWindData
from solar_mission_control.processing.alignment import align_solar_wind_hourly, floor_to_hour
from solar_mission_control.processing.finite_numbers import is_finite_number
from solar_mission_control.science.coupling import dawn_dusk_electric_field_mv_m, dynamic_pressure_npa, newell_coupling


@dataclass(frozen=True)
class HourlyFeatureVector:
    hour: datetime
    feature_available_at: datetime
    speed_kms: float
    density_cc: float
    bz_nt: float
    by_nt: float
    pdyn_npa: float
    ey_mv_m: float
    newell: float
    dst_nt: float
    kp: Optional[float] = None
    southward_bz5_hours_6h: float = 0.0
    southward_bz10_hours_6h: float = 0.0
    cum_newell_6h: float = 0.0
    cum_ey_pos_6h: float = 0.0
    speed_std_6h: float = 0.0


def build_hourly_features(
    solar_wind: Sequence[SolarWindData],
    dst: Sequence[DstObservation],
    kp: Sequence[KpObservation] = (),
) -> List[HourlyFeatureVector]:
    """Assemble causally-ordered hourly training features carrying feature_available_at."""
    sw_hourly = align_solar_wind_hourly(solar_wind)
    dst_by_hr: Dict[datetime, DstObservation] = {floor_to_hour(d.timestamp): d for d in dst if is_finite_number(d.dst)}
    kp_by_hr: Dict[datetime, KpObservation] = {floor_to_hour(k.timestamp): k for k in kp if is_finite_number(k.kp)}

    vectors: List[HourlyFeatureVector] = []
    for hr in sorted(sw_hourly.keys()):
        sw = sw_hourly[hr]
        d_obs = dst_by_hr.get(hr)
        if d_obs is None:
            continue
        speed = sw.get("speed")
        bz = sw.get("bz")
        if speed is None or bz is None:
            continue
        dens = sw.get("density") if sw.get("density") is not None else 5.0
        by = sw.get("by") if sw.get("by") is not None else 0.0
        pdyn = dynamic_pressure_npa(speed, dens) or 1.5
        ey = dawn_dusk_electric_field_mv_m(speed, bz) or 0.0
        nc = newell_coupling(speed, by, bz) or 0.0
        kp_obs = kp_by_hr.get(hr)
        win_start = hr - timedelta(hours=5)
        recent = [prev for prev in vectors if prev.hour >= win_start]
        bz5_6h = float(sum(1 for p in recent if p.bz_nt < -5.0) + (1 if float(bz) < -5.0 else 0))
        bz10_6h = float(sum(1 for p in recent if p.bz_nt < -10.0) + (1 if float(bz) < -10.0 else 0))
        cum_nc_6h = float(sum(p.newell for p in recent) + float(nc))
        cum_ey_6h = float(sum(max(0.0, p.ey_mv_m) for p in recent) + max(0.0, float(ey)))
        speeds = [p.speed_kms for p in recent] + [float(speed)]
        if len(speeds) >= 2:
            mean_v = sum(speeds) / len(speeds)
            std_v = math.sqrt(sum((sv - mean_v) ** 2 for sv in speeds) / len(speeds))
        else:
            std_v = 0.0
        vectors.append(
            HourlyFeatureVector(
                hour=hr,
                feature_available_at=hr,
                speed_kms=float(speed),
                density_cc=float(dens),
                bz_nt=float(bz),
                by_nt=float(by),
                pdyn_npa=float(pdyn),
                ey_mv_m=float(ey),
                newell=float(nc),
                dst_nt=float(d_obs.dst),
                kp=float(kp_obs.kp) if kp_obs is not None else None,
                southward_bz5_hours_6h=bz5_6h,
                southward_bz10_hours_6h=bz10_6h,
                cum_newell_6h=round(cum_nc_6h, 2),
                cum_ey_pos_6h=round(cum_ey_6h, 3),
                speed_std_6h=round(std_v, 2),
            )
        )
    return vectors
