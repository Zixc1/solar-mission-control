"""Measurement freshness evaluation relative to the injectable clock."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from solar_mission_control.core.clock import ensure_utc, utcnow
from solar_mission_control.domain.enums import QualityStatus


@dataclass(frozen=True)
class FreshnessResult:
    status: QualityStatus
    age_seconds: Optional[float]
    max_age_seconds: float
    is_fresh: bool


def evaluate_freshness(
    observation_time: Optional[datetime],
    max_age_seconds: float,
    reference_time: Optional[datetime] = None,
) -> FreshnessResult:
    """Classify an observation as VALID, STALE, or UNAVAILABLE based on clock age."""
    if observation_time is None:
        return FreshnessResult(
            status=QualityStatus.UNAVAILABLE,
            age_seconds=None,
            max_age_seconds=float(max_age_seconds),
            is_fresh=False,
        )
    now = ensure_utc(reference_time) if reference_time is not None else utcnow()
    obs = ensure_utc(observation_time)
    age = (now - obs).total_seconds()
    if age < -300.0:
        # Far-future timestamp indicates clock or upstream timestamp corruption
        return FreshnessResult(
            status=QualityStatus.INVALID,
            age_seconds=age,
            max_age_seconds=float(max_age_seconds),
            is_fresh=False,
        )
    age = max(0.0, age)
    if age > float(max_age_seconds):
        return FreshnessResult(
            status=QualityStatus.STALE,
            age_seconds=age,
            max_age_seconds=float(max_age_seconds),
            is_fresh=False,
        )
    return FreshnessResult(
        status=QualityStatus.VALID,
        age_seconds=age,
        max_age_seconds=float(max_age_seconds),
        is_fresh=True,
    )
