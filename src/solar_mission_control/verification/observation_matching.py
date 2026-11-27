"""Deduplicated forecast-to-observation matching respecting availability and target intervals."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Optional, Sequence

from solar_mission_control.core.clock import ensure_utc
from solar_mission_control.processing.timestamps import parse_utc_timestamp
from solar_mission_control.verification.availability_rules import (
    is_causally_issued_before_target,
    is_eligible_strict_observation,
)


@dataclass(frozen=True)
class MatchedPair:
    forecast_id: str
    model_version: str
    horizon_hours: int
    issued_at: datetime
    target_start: datetime
    predicted: float
    observed: float
    persistence: Optional[float] = None
    lower: Optional[float] = None
    upper: Optional[float] = None


def match_forecasts_to_observations(
    forecasts: Sequence[Dict],
    observations: Dict[str, Dict],
    *,
    reference_time: datetime,
    allow_legacy: bool = False,
    value_key: str = "dst_nt",
    obs_key: str = "dst",
) -> List[MatchedPair]:
    """Match forecast issuances to observed targets deduplicating multiple sub-hour runs."""
    best_by_target: Dict[tuple, MatchedPair] = {}
    for fc in forecasts:
        issued = parse_utc_timestamp(fc.get("issued_at"))
        t_start = parse_utc_timestamp(fc.get("target_start"))
        if issued is None or t_start is None:
            continue
        if not is_causally_issued_before_target(issued, t_start):
            continue
        obs = observations.get(t_start.isoformat())
        if obs is None:
            continue
        first_seen = parse_utc_timestamp(obs.get("first_seen_at"))
        if not is_eligible_strict_observation(
            availability_status=str(obs.get("availability_status", "UNKNOWN_LEGACY")),
            first_seen_at=first_seen,
            reference_time=reference_time,
            allow_legacy=allow_legacy,
        ):
            continue
        pred_v = fc.get(value_key)
        obs_v = obs.get(obs_key)
        if pred_v is None or obs_v is None:
            continue
        pers_v = fc.get("persistence")
        pair = MatchedPair(
            forecast_id=str(fc.get("forecast_id", "")),
            model_version=str(fc.get("model_version", "unknown")),
            horizon_hours=int(fc.get("horizon_hours", 1)),
            issued_at=issued,
            target_start=t_start,
            predicted=float(pred_v),
            observed=float(obs_v),
            persistence=float(pers_v) if pers_v is not None else None,
            lower=float(fc["conformal_lower_nt"]) if fc.get("conformal_lower_nt") is not None else None,
            upper=float(fc["conformal_upper_nt"]) if fc.get("conformal_upper_nt") is not None else None,
        )
        dedupe_key = (pair.model_version, pair.horizon_hours, pair.target_start)
        prev = best_by_target.get(dedupe_key)
        if prev is None or pair.issued_at > prev.issued_at:
            best_by_target[dedupe_key] = pair
    return sorted(best_by_target.values(), key=lambda p: (p.target_start, p.horizon_hours))
