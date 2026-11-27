"""Dst nowcast verification segmented by model_version, horizon, and storm/quiet regime."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Any, Dict, List, Sequence

from solar_mission_control.verification.bootstrap import bootstrap_skill_ci
from solar_mission_control.verification.conformal import evaluate_interval_coverage_and_width
from solar_mission_control.verification.event_scores import compute_event_contingency, storm_quiet_breakdown
from solar_mission_control.verification.metrics import compute_continuous_metrics
from solar_mission_control.verification.observation_matching import match_forecasts_to_observations


def verify_dst_forecasts(
    forecasts: Sequence[Dict[str, Any]],
    dst_observations: Dict[str, Dict[str, Any]],
    *,
    reference_time: datetime,
    truth_mode: str = "as_known_then",
    allow_legacy: bool = False,
) -> Dict[str, Any]:
    """Verify archived Dst forecasts separated by model version and forecast horizon."""
    pairs = match_forecasts_to_observations(
        forecasts,
        dst_observations,
        reference_time=reference_time,
        allow_legacy=allow_legacy,
        value_key="dst_nt",
        obs_key="dst",
    )
    by_version: Dict[str, Dict[str, Any]] = {}
    grouped: Dict[tuple[str, int], List] = defaultdict(list)
    for p in pairs:
        grouped[(p.model_version, p.horizon_hours)].append(p)

    for (ver, horizon), grp in sorted(grouped.items()):
        preds = [p.predicted for p in grp]
        obs = [p.observed for p in grp]
        pers = [p.persistence for p in grp if p.persistence is not None]
        pers_arg = pers if len(pers) == len(grp) else None
        cont = compute_continuous_metrics(preds, obs, pers_arg)
        events = compute_event_contingency(preds, obs, threshold=-50.0, less_than=True)
        regimes = storm_quiet_breakdown(preds, obs, pers_arg, storm_threshold=-50.0, less_than=True)
        boot = bootstrap_skill_ci(preds, obs, pers_arg) if pers_arg else None
        with_ci = [p for p in grp if p.lower is not None and p.upper is not None]
        interval = (
            evaluate_interval_coverage_and_width(
                [p.observed for p in with_ci],
                [float(p.lower) for p in with_ci],  # type: ignore[arg-type]
                [float(p.upper) for p in with_ci],  # type: ignore[arg-type]
            )
            if with_ci
            else {"n": 0, "empirical_coverage": None, "mean_interval_width": None}
        )
        by_version.setdefault(ver, {})[f"{horizon}h"] = {
            "continuous": cont,
            "storm_events": events,
            "regimes": regimes,
            "bootstrap_skill": boot,
            "interval": interval,
        }

    return {
        "truth_mode": truth_mode,
        "allow_legacy": allow_legacy,
        "total_matched": len(pairs),
        "by_model_version": by_version,
    }
