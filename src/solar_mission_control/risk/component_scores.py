"""Individual domain risk component calculators returning None (never 0) when unavailable."""

from __future__ import annotations

import math
from typing import Optional, Tuple

from solar_mission_control.core.constants import XRAY_CLASS_THRESHOLDS
from solar_mission_control.domain.enums import QualityStatus
from solar_mission_control.domain.telemetry import Measurement
from solar_mission_control.processing.finite_numbers import is_finite_number


def flux_to_xray_class(flux: Optional[float]) -> str:
    """Convert GOES long-channel flux [W/m^2] to NOAA flare class; return 'N/A' if missing/<=0."""
    if not is_finite_number(flux) or float(flux) <= 0.0:
        return "N/A"
    f = float(flux)
    for letter, thresh in XRAY_CLASS_THRESHOLDS:
        if f >= thresh:
            mag = f / thresh
            return f"{letter}{mag:.1f}"
    return f"A{f / 1e-8:.1f}"


def flux_to_r_scale(flux: Optional[float]) -> str:
    if not is_finite_number(flux) or float(flux) <= 0.0:
        return "N/A"
    f = float(flux)
    if f >= 2e-3:
        return "R5"
    if f >= 1e-3:
        return "R4"
    if f >= 1e-4:
        return "R3"
    if f >= 5e-5:
        return "R2"
    if f >= 1e-5:
        return "R1"
    return "R0"


def score_xray(meas: Optional[Measurement]) -> Tuple[Optional[float], str]:
    if meas is None or meas.quality_status != QualityStatus.VALID.value or not is_finite_number(meas.value):
        return None, f"X-ray unavailable ({meas.quality_status if meas else 'MISSING'})"
    flux = float(meas.value)
    if flux <= 0.0:
        return None, "X-ray non-positive flux (INVALID)"
    # Log-scaled risk from B1 (1e-7) -> 5 to X10 (1e-3) -> 100
    log_f = math.log10(flux)
    score = max(0.0, min(100.0, (log_f + 7.2) * 24.0))
    cls = flux_to_xray_class(flux)
    reason = f"GOES X-ray {cls} ({flux_to_r_scale(flux)})" if score >= 25 else f"Background X-ray ({cls})"
    return round(score, 1), reason


def score_protons(meas: Optional[Measurement]) -> Tuple[Optional[float], str]:
    if meas is None or meas.quality_status != QualityStatus.VALID.value or not is_finite_number(meas.value):
        return None, f"Proton flux unavailable ({meas.quality_status if meas else 'MISSING'})"
    flux = float(meas.value)
    if flux < 0.0:
        return None, "Negative proton flux (INVALID)"
    if flux < 1.0:
        return 5.0, "Background >=10 MeV proton flux"
    score = max(5.0, min(100.0, 20.0 * math.log10(max(1.0, flux)) + 15.0))
    reason = f"Elevated >=10 MeV protons ({flux:.1f} pfu)" if flux >= 10.0 else f"Nominal protons ({flux:.2f} pfu)"
    return round(score, 1), reason


def score_geomagnetic(kp_meas: Optional[Measurement]) -> Tuple[Optional[float], str]:
    if kp_meas is None or kp_meas.quality_status != QualityStatus.VALID.value or not is_finite_number(kp_meas.value):
        return None, f"Kp unavailable ({kp_meas.quality_status if kp_meas else 'MISSING'})"
    kp = max(0.0, min(9.0, float(kp_meas.value)))
    score = round(min(100.0, (kp / 9.0) * 100.0), 1)
    if kp >= 7.0:
        reason = f"Strong geomagnetic storm (Kp {kp:.1f})"
    elif kp >= 5.0:
        reason = f"Geomagnetic storm conditions (Kp {kp:.1f})"
    elif kp >= 4.0:
        reason = f"Active geomagnetic conditions (Kp {kp:.1f})"
    else:
        reason = f"Quiet geomagnetic conditions (Kp {kp:.1f})"
    return score, reason


def score_solar_wind(speed_meas: Optional[Measurement], bz_meas: Optional[Measurement]) -> Tuple[Optional[float], str]:
    if (
        speed_meas is None
        or bz_meas is None
        or speed_meas.quality_status != QualityStatus.VALID.value
        or bz_meas.quality_status != QualityStatus.VALID.value
        or not is_finite_number(speed_meas.value)
        or not is_finite_number(bz_meas.value)
    ):
        return None, "Solar wind speed or IMF Bz unavailable/stale/invalid"
    speed = float(speed_meas.value)
    bz = float(bz_meas.value)
    speed_part = max(0.0, min(50.0, (speed - 350.0) / 11.0))
    bz_part = max(0.0, min(50.0, (-bz) * 2.5)) if bz < 0.0 else 0.0
    score = round(min(100.0, speed_part + bz_part), 1)
    if bz <= -10.0 or speed >= 650.0:
        reason = f"Geoeffective solar wind ({speed:.0f} km/s, Bz {bz:+.1f} nT)"
    elif bz <= -5.0 or speed >= 500.0:
        reason = f"Enhanced solar wind ({speed:.0f} km/s, Bz {bz:+.1f} nT)"
    else:
        reason = f"Normal solar wind ({speed:.0f} km/s, Bz {bz:+.1f} nT)"
    return score, reason
