"""Solar wind - magnetosphere coupling functions (Newell, Akasofu epsilon, dynamic pressure)."""

from __future__ import annotations

from datetime import timedelta
import math
from typing import Any, Dict, Optional, Sequence

from solar_mission_control.domain.telemetry import SolarWindData
from solar_mission_control.processing.finite_numbers import is_finite_number


def imf_clock_angle(by_nt: Optional[float], bz_nt: Optional[float]) -> Optional[float]:
    """Compute IMF clock angle theta_c = atan2(|By|, Bz) in radians [0, pi]."""
    if not (is_finite_number(by_nt) and is_finite_number(bz_nt)):
        return None
    return math.atan2(abs(float(by_nt)), float(bz_nt))


def newell_coupling(
    speed_kms: Optional[float],
    by_nt: Optional[float],
    bz_nt: Optional[float],
) -> Optional[float]:
    """Newell et al. (2007) universal coupling function dPhi_MP/dt = v^(4/3) * B_T^(2/3) * sin^(8/3)(theta_c/2)."""
    if not (is_finite_number(speed_kms) and is_finite_number(by_nt) and is_finite_number(bz_nt)):
        return None
    v = float(speed_kms)
    if v <= 0.0:
        return None
    by = float(by_nt)
    bz = float(bz_nt)
    bt_yz = math.hypot(by, bz)
    if bt_yz == 0.0:
        return 0.0
    theta_c = math.atan2(abs(by), bz)
    sin_half = abs(math.sin(theta_c / 2.0))
    return (v ** (4.0 / 3.0)) * (bt_yz ** (2.0 / 3.0)) * (sin_half ** (8.0 / 3.0))


def dynamic_pressure_npa(speed_kms: Optional[float], density_cc: Optional[float]) -> Optional[float]:
    """Solar wind proton dynamic pressure P_dyn = 1.6726e-6 * n(cm^-3) * v(km/s)^2 [nPa]."""
    if not (is_finite_number(speed_kms) and is_finite_number(density_cc)):
        return None
    v = float(speed_kms)
    n = float(density_cc)
    if v < 0.0 or n < 0.0:
        return None
    return 1.6726219e-6 * n * (v ** 2)


def dawn_dusk_electric_field_mv_m(speed_kms: Optional[float], bz_nt: Optional[float]) -> Optional[float]:
    """Convection electric field E_y = -v * Bz * 1e-3 [mV/m]; positive for southward Bz < 0."""
    if not (is_finite_number(speed_kms) and is_finite_number(bz_nt)):
        return None
    return -float(speed_kms) * float(bz_nt) * 1e-3


def compute_magnetosphere_coupling(
    solar_wind: Sequence[SolarWindData],
    kp: Optional[float] = None,
) -> Dict[str, Any]:
    """Experimental clock-angle-aware magnetosphere coupling diagnostics (Boyle, Akasofu epsilon, FAC)."""
    ordered = sorted((s for s in solar_wind if s.timestamp is not None), key=lambda s: s.timestamp)
    if not ordered:
        return {"available": False, "experimental": True}

    def _latest(attr: str) -> Optional[float]:
        for row in reversed(ordered):
            val = getattr(row, attr, None)
            if is_finite_number(val):
                return float(val)
        return None

    v = _latest("speed")
    n = _latest("density")
    by = _latest("by")
    bz = _latest("bz")
    if v is None or bz is None:
        return {"available": False, "experimental": True}
    v = max(0.0, v)
    n_val = max(0.0, n) if n is not None else 0.0
    by_val = by if by is not None else 0.0
    bt_yz = math.hypot(by_val, bz)
    theta = math.acos(max(-1.0, min(1.0, bz / bt_yz))) if bt_yz > 0 else 0.0
    sh = math.sin(theta / 2.0)

    boyle = 1.0e-4 * v * v + 11.7 * bt_yz * (sh ** 3)
    epsilon = 2.0e-3 * v * bt_yz * bt_yz * (sh ** 4)
    pdyn = dynamic_pressure_npa(v, n_val) if n is not None else None
    newell = newell_coupling(v, by_val, bz)

    latest_ts = ordered[-1].timestamp
    prior = [
        x for x in ordered[:-1]
        if x.timestamp >= latest_ts - timedelta(minutes=15) and is_finite_number(x.bz)
    ]
    dbzdt = (
        abs(bz - float(prior[0].bz)) / max(1.0, (latest_ts - prior[0].timestamp).total_seconds() / 60.0)
        if prior
        else 0.0
    )
    erec = 1.0e-3 * v * bt_yz * (sh ** 2)
    fac = min(10.0, 0.45 * erec + 0.85 * math.sqrt(max(0.0, pdyn or 0.0)) + 0.60 * dbzdt)
    obs_kp = float(kp) if is_finite_number(kp) else None
    activity = (
        "unavailable"
        if obs_kp is None
        else ("storm_level" if obs_kp >= 5.0 else ("active" if obs_kp >= 4.0 else "quiet_to_unsettled"))
    )
    applicability = "extrapolated_strong_driving" if boyle > 160.0 else "quasi_steady_screening"
    return {
        "available": True,
        "experimental": True,
        "newell_coupling": round(newell, 1) if is_finite_number(newell) else None,
        "polar_cap_potential_kv": round(boyle, 1),
        "akasofu_epsilon_gw": round(epsilon, 1),
        "dynamic_pressure_npa": round(pdyn, 2) if pdyn is not None else None,
        "fac_activity_index": round(fac, 2),
        "dbz_dt_nt_per_min": round(dbzdt, 3),
        "observed_kp_context": round(obs_kp, 2) if obs_kp is not None else None,
        "activity_context": activity,
        "fac_alert_context_supported": bool(obs_kp is not None and obs_kp >= 4.0),
        "applicability": applicability,
        "saturation_not_modeled": True,
        "fac_normalization_version": "v5.3-exp1",
        "note": "Empirical diagnostics; FAC is a normalized screening index, not a current inversion.",
    }
