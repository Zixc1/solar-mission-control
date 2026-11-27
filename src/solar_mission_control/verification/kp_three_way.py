"""Aligned three-way Kp verification (SMC vs NOAA SWPC vs issuance-time persistence)."""

from __future__ import annotations

from typing import Any, Dict, List

from solar_mission_control.domain.enums import TargetSemantics
from solar_mission_control.verification.bootstrap import bootstrap_skill_ci
from solar_mission_control.verification.event_scores import compute_event_contingency
from solar_mission_control.verification.metrics import compute_continuous_metrics


def verify_kp_three_way(
    smc_by_target: Dict[str, float],
    noaa_by_target: Dict[str, float],
    persistence_by_target: Dict[str, float],
    observed_by_target: Dict[str, float],
    *,
    target_semantics: str = TargetSemantics.KP_THREE_HOUR_INTERVAL.value,
) -> Dict[str, Any]:
    """Compare SMC, NOAA SWPC, and issuance-time persistence on IDENTICAL 3-hour UTC Kp targets."""
    common_targets = sorted(
        set(smc_by_target) & set(noaa_by_target) & set(persistence_by_target) & set(observed_by_target)
    )
    if not common_targets:
        return {
            "available": False,
            "common_target_count": 0,
            "target_semantics": target_semantics,
            "reason": "No common verified 3-hour Kp targets across all three methods",
        }

    smc = [smc_by_target[t] for t in common_targets]
    noaa = [noaa_by_target[t] for t in common_targets]
    pers = [persistence_by_target[t] for t in common_targets]
    obs = [observed_by_target[t] for t in common_targets]

    methods = {
        "smc": {
            "continuous": compute_continuous_metrics(smc, obs, pers),
            "storm_g1_plus": compute_event_contingency(smc, obs, threshold=5.0, less_than=False),
            "bootstrap_vs_persistence": bootstrap_skill_ci(smc, obs, pers),
        },
        "noaa_swpc": {
            "continuous": compute_continuous_metrics(noaa, obs, pers),
            "storm_g1_plus": compute_event_contingency(noaa, obs, threshold=5.0, less_than=False),
            "bootstrap_vs_persistence": bootstrap_skill_ci(noaa, obs, pers),
        },
        "persistence": {
            "continuous": compute_continuous_metrics(pers, obs, pers),
            "storm_g1_plus": compute_event_contingency(pers, obs, threshold=5.0, less_than=False),
        },
    }

    winner = min(
        ("smc", "noaa_swpc", "persistence"),
        key=lambda m: float(methods[m]["continuous"]["rmse"] if methods[m]["continuous"]["rmse"] is not None else 1e9),
    )

    return {
        "available": True,
        "common_target_count": len(common_targets),
        "target_semantics": target_semantics,
        "methods": methods,
        "rmse_winner": winner,
    }
