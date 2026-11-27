"""Observation and forecast risk blending rules."""

from __future__ import annotations

from typing import Optional

from solar_mission_control.core.constants import RISK_LEVEL_THRESHOLDS
from solar_mission_control.domain.enums import RiskLevel


def score_to_risk_level(score: Optional[float]) -> str:
    """Map finite score [0, 100] to RiskLevel; return UNAVAILABLE when score is None."""
    if score is None:
        return RiskLevel.UNAVAILABLE.value
    for label, threshold in RISK_LEVEL_THRESHOLDS:
        if score >= threshold:
            return label
    return RiskLevel.NOMINAL.value


def blend_observation_and_forecast(
    observation_score: Optional[float],
    forecast_score: Optional[float],
    forecast_weight: float = 0.20,
) -> Optional[float]:
    """Blend observation and forecast scores without fabricating unavailable observations."""
    if observation_score is None:
        return None
    if forecast_score is None:
        return round(observation_score, 1)
    w = max(0.0, min(1.0, float(forecast_weight)))
    return round((1.0 - w) * observation_score + w * forecast_score, 1)
