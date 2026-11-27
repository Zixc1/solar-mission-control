"""Solar wind - magnetosphere coupling functions (Newell, Akasofu epsilon, dynamic pressure)."""

from __future__ import annotations

import math
from typing import Optional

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
