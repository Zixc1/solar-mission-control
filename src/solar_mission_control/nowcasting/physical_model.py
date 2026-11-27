"""Burton (1975) / O'Brien-McPherron (2000) physical ring-current Dst evolution model."""

from __future__ import annotations

import math


def predict_dst_physical(
    current_dst_nt: float,
    ey_mv_m: float,
    pdyn_npa: float,
    horizon_hours: int,
) -> float:
    """Integrate Burton/O'Brien-McPherron ring current equation forward by ``horizon_hours``."""
    b_press = 7.26
    c_quiet = 11.0
    dst_star = float(current_dst_nt) - b_press * math.sqrt(max(0.05, float(pdyn_npa))) + c_quiet
    ey_pos = max(0.0, float(ey_mv_m) - 0.5)
    q_inject = -4.4 * ey_pos
    tau_hours = max(3.0, 2.4 * math.exp(9.74 / (4.69 + max(0.0, float(ey_mv_m)))))

    for _ in range(max(1, int(horizon_hours))):
        d_dst = q_inject - (dst_star / tau_hours)
        dst_star += d_dst

    dst_pred = dst_star + b_press * math.sqrt(max(0.05, float(pdyn_npa))) - c_quiet
    return round(max(-600.0, min(100.0, dst_pred)), 2)


def dst_to_kp_estimate(dst_nt: float, newell: float = 0.0) -> float:
    """Empirical mapping from Dst and Newell coupling to 0-9 planetary Kp scale."""
    kp_dst = max(0.0, min(9.0, 1.0 + max(0.0, -dst_nt) / 22.0))
    kp_nc = max(0.0, min(9.0, (max(0.0, newell) / 3500.0) ** 0.7 * 5.0))
    return round(min(9.0, max(0.0, 0.65 * kp_dst + 0.35 * kp_nc)), 2)
