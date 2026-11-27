"""Deterministic Monte Carlo CME arrival-time uncertainty distribution (km/s units)."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Optional

import numpy as np

from solar_mission_control.core.clock import ensure_utc
from solar_mission_control.domain.solar_events import CME, CMEArrivalDistribution
from solar_mission_control.processing.finite_numbers import is_finite_number
from solar_mission_control.science.cme_transit import dbm_transit_hours


def estimate_cme_arrival_uncertainty(
    cme: CME,
    *,
    ambient_wind_kms: float = 400.0,
    drag_gamma_km_inv: float = 0.2e-7,
    n_samples: int = 200,
    seed: int = 42,
) -> Optional[CMEArrivalDistribution]:
    """Compute p10/median/p90 arrival window using deterministic seeded perturbations."""
    if cme.start_time is None or not is_finite_number(cme.speed_kms):
        return None
    v0 = float(cme.speed_kms)
    if v0 <= 0.0:
        return None
    rng = np.random.default_rng(seed)
    v_draws = np.clip(rng.normal(v0, max(50.0, 0.12 * v0), size=n_samples), 200.0, 3500.0)
    w_draws = np.clip(rng.normal(ambient_wind_kms, 50.0, size=n_samples), 250.0, 800.0)
    g_draws = np.clip(rng.lognormal(np.log(drag_gamma_km_inv), 0.35, size=n_samples), 0.05e-7, 1.0e-7)

    hours = np.array([
        dbm_transit_hours(float(vv), float(ww), float(gg))
        for vv, ww, gg in zip(v_draws, w_draws, g_draws)
    ])
    p10, med, p90 = (float(np.percentile(hours, q)) for q in (10, 50, 90))
    t0 = ensure_utc(cme.start_time)
    return CMEArrivalDistribution(
        activity_id=cme.activity_id,
        median_transit_hours=round(med, 2),
        p10_transit_hours=round(p10, 2),
        p90_transit_hours=round(p90, 2),
        median_arrival_utc=(t0 + timedelta(hours=med)).isoformat(),
        p10_arrival_utc=(t0 + timedelta(hours=p10)).isoformat(),
        p90_arrival_utc=(t0 + timedelta(hours=p90)).isoformat(),
        speed_kms=v0,
        ambient_wind_kms=ambient_wind_kms,
        drag_gamma_km_inv=drag_gamma_km_inv,
    )
