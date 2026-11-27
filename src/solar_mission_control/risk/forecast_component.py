"""Nullable forecast risk component and outlook calculator (never coerces missing to 0%)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple

from solar_mission_control.domain.forecasts import ExternalForecastPoint, ForecastOutlook
from solar_mission_control.processing.finite_numbers import is_finite_number


def calculate_forecast_component(
    kp_forecasts: Sequence[ExternalForecastPoint],
    probabilities: Sequence[Dict[str, Any]],
) -> Tuple[Optional[float], ForecastOutlook]:
    """Compute forward-looking risk component strictly preserving unavailability when absent."""
    missing: List[str] = []
    kp_vals = [float(p.value) for p in kp_forecasts if is_finite_number(p.value)]
    peak_kp: Optional[float] = max(kp_vals) if kp_vals else None
    if peak_kp is None:
        missing.append("kp_forecast")

    m_prob: Optional[float] = None
    x_prob: Optional[float] = None
    p_prob: Optional[float] = None
    if probabilities:
        latest = probabilities[0]
        if is_finite_number(latest.get("m_class_1_day")):
            m_prob = float(latest["m_class_1_day"])
        if is_finite_number(latest.get("x_class_1_day")):
            x_prob = float(latest["x_class_1_day"])
        if is_finite_number(latest.get("protons_10mev_1_day")):
            p_prob = float(latest["protons_10mev_1_day"])
    if m_prob is None and x_prob is None:
        missing.append("flare_probability")

    if peak_kp is None and m_prob is None and x_prob is None:
        return None, ForecastOutlook(
            available=False,
            level="UNAVAILABLE",
            peak_kp=None,
            m_flare_prob=None,
            x_flare_prob=None,
            proton_prob=None,
            missing_products=missing,
            summary="Forecast products unavailable",
        )

    parts: List[float] = []
    if peak_kp is not None:
        parts.append(min(100.0, (peak_kp / 9.0) * 100.0))
    if m_prob is not None or x_prob is not None:
        flare_score = min(100.0, (m_prob or 0.0) * 0.5 + (x_prob or 0.0) * 1.2)
        parts.append(flare_score)
    fc_score = round(max(parts), 1)

    if fc_score >= 75:
        lvl = "HIGH"
    elif fc_score >= 45:
        lvl = "MODERATE"
    elif fc_score >= 25:
        lvl = "ELEVATED"
    else:
        lvl = "NOMINAL"

    return fc_score, ForecastOutlook(
        available=True,
        level=lvl,
        peak_kp=peak_kp,
        m_flare_prob=m_prob,
        x_flare_prob=x_prob,
        proton_prob=p_prob,
        missing_products=missing,
        summary=f"Forecast outlook {lvl} (peak Kp {peak_kp:.1f})" if peak_kp is not None else f"Forecast outlook {lvl}",
    )
