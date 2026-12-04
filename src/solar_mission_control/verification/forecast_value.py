"""Comprehensive v6.2 forecast-value evaluation across 5 axes, episodes, and issued intervals."""

from __future__ import annotations

import math
from collections import defaultdict
from typing import Any, Dict, Iterable, List, Optional, Sequence

import numpy as np

from solar_mission_control.verification.bootstrap import bootstrap_skill_ci
from solar_mission_control.verification.conformal import evaluate_interval_coverage_and_width
from solar_mission_control.verification.event_scores import compute_event_contingency, evaluate_storm_episodes
from solar_mission_control.verification.metrics import compute_continuous_metrics


def classify_dst_regime(dst_nt: float) -> str:
    val = float(dst_nt)
    if val <= -100.0:
        return "intense_storm"
    if val <= -50.0:
        return "moderate_storm"
    if val <= -30.0:
        return "active_minor"
    return "quiet"


def _evaluate_group(rows: Sequence[Dict[str, Any]], *, alpha: float = 0.10) -> Dict[str, Any]:
    if not rows:
        return {
            "n": 0,
            "continuous": compute_continuous_metrics([], []),
            "skill_vs_climatology": None,
            "bootstrap_skill": None,
            "storm_events": compute_event_contingency([], []),
            "uncertainty": evaluate_interval_coverage_and_width([], [], [], alpha=alpha),
        }

    preds = [float(r["predicted_dst_nt"]) for r in rows]
    obs = [float(r["observed_dst_nt"]) for r in rows]
    pers = [float(r["persistence_dst_nt"]) for r in rows if r.get("persistence_dst_nt") is not None]
    pers_arg = pers if len(pers) == len(rows) else None

    cont = compute_continuous_metrics(preds, obs, pers_arg)
    clim_vals = [float(r["climatology_dst_nt"]) for r in rows if r.get("climatology_dst_nt") is not None]
    skill_clim: Optional[float] = None
    if len(clim_vals) == len(rows) and cont["rmse"] is not None:
        clim_rmse = float(np.sqrt(np.mean((np.asarray(clim_vals, dtype=float) - np.asarray(obs, dtype=float)) ** 2)))
        if clim_rmse > 1e-12:
            skill_clim = round(1.0 - (float(cont["rmse"]) / clim_rmse), 4)

    boot = bootstrap_skill_ci(preds, obs, pers_arg, n_resamples=300, seed=42) if pers_arg and len(rows) >= 8 else None
    storm_ev = compute_event_contingency(preds, obs, threshold=-50.0, less_than=True)

    with_iv = [r for r in rows if r.get("lower_nt") is not None and r.get("upper_nt") is not None]
    unc = evaluate_interval_coverage_and_width(
        [float(r["observed_dst_nt"]) for r in with_iv],
        [float(r["lower_nt"]) for r in with_iv],
        [float(r["upper_nt"]) for r in with_iv],
        alpha=alpha,
    )
    return {
        "n": len(rows),
        "continuous": cont,
        "skill_vs_climatology": skill_clim,
        "bootstrap_skill": boot,
        "storm_events": storm_ev,
        "uncertainty": unc,
    }


def _group_by_key(rows: Sequence[Dict[str, Any]], key: str, *, alpha: float = 0.10) -> Dict[str, Dict[str, Any]]:
    buckets: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for r in rows:
        buckets[str(r.get(key) or "UNKNOWN")].append(r)
    return {k: _evaluate_group(v, alpha=alpha) for k, v in sorted(buckets.items())}


def evaluate_forecast_value(
    records: Sequence[Dict[str, Any]],
    *,
    truth_mode: str = "as_known_then",
    alpha: float = 0.10,
) -> Dict[str, Any]:
    """Compute overall, 5-axis breakdowns, storm-episode, and issued-interval uncertainty metrics."""
    rows = [dict(r) for r in records if r.get("predicted_dst_nt") is not None and r.get("observed_dst_nt") is not None]
    overall = _evaluate_group(rows, alpha=alpha)

    # Breakdown 1: Forecast horizon
    horizon_buckets: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for r in rows:
        horizon_buckets[f"{int(r['horizon_hours'])}h"].append(r)
    by_horizon = {k: _evaluate_group(v, alpha=alpha) for k, v in sorted(horizon_buckets.items(), key=lambda kv: int(kv[0].rstrip("h")))}

    # Breakdown 2: Activity regime
    regime_buckets: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for r in rows:
        reg = classify_dst_regime(float(r["observed_dst_nt"]))
        regime_buckets[reg].append(r)
        regime_buckets["storm" if float(r["observed_dst_nt"]) <= -50.0 else "non_storm"].append(r)
    by_regime = {k: _evaluate_group(v, alpha=alpha) for k, v in sorted(regime_buckets.items())}

    # Breakdown 3: Input quality
    by_input_quality = _group_by_key(rows, "input_quality", alpha=alpha)

    # Breakdown 4: Source-switch condition
    switch_buckets: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for r in rows:
        switch_buckets["source_switched" if r.get("source_switched") else "steady_source"].append(r)
    by_source_switch = {k: _evaluate_group(v, alpha=alpha) for k, v in sorted(switch_buckets.items())}

    # Breakdown 5: Model / fallback mode
    by_fallback_mode = _group_by_key(rows, "fallback_mode", alpha=alpha)

    # Event-oriented episode evaluation at primary 3h horizon (or smallest available horizon)
    horizons_present = sorted({int(r["horizon_hours"]) for r in rows})
    ep_h = 3 if 3 in horizons_present else (horizons_present[0] if horizons_present else 1)
    ep_rows = sorted([r for r in rows if int(r["horizon_hours"]) == ep_h], key=lambda r: str(r["target_start"]))
    storm_episodes = evaluate_storm_episodes(
        [str(r["target_start"]) for r in ep_rows],
        [float(r["predicted_dst_nt"]) for r in ep_rows],
        [float(r["observed_dst_nt"]) for r in ep_rows],
        threshold=-50.0,
        recovery_threshold=-30.0,
        onset_window_hours=6,
    )

    # Uncertainty stratified across key operational dimensions
    uncertainty_stratified = {
        "by_horizon": {k: v["uncertainty"] for k, v in by_horizon.items()},
        "by_regime": {k: v["uncertainty"] for k, v in by_regime.items()},
        "by_input_quality": {k: v["uncertainty"] for k, v in by_input_quality.items()},
        "by_source_switch": {k: v["uncertainty"] for k, v in by_source_switch.items()},
    }

    # Diagnostic correlation between ensemble spread and absolute forecast error
    spread_pairs = [
        (float(r["ensemble_spread_nt"]), abs(float(r["predicted_dst_nt"]) - float(r["observed_dst_nt"])))
        for r in rows
        if r.get("ensemble_spread_nt") is not None
    ]
    spread_corr: Optional[float] = None
    if len(spread_pairs) >= 10:
        sp_arr = np.asarray([p[0] for p in spread_pairs], dtype=float)
        er_arr = np.asarray([p[1] for p in spread_pairs], dtype=float)
        if float(np.std(sp_arr)) > 1e-12 and float(np.std(er_arr)) > 1e-12:
            c = float(np.corrcoef(sp_arr, er_arr)[0, 1])
            if math.isfinite(c):
                spread_corr = round(c, 4)

    return {
        "truth_mode": truth_mode,
        "episode_horizon_hours": ep_h,
        "overall": overall,
        "by_horizon": by_horizon,
        "by_regime": by_regime,
        "by_input_quality": by_input_quality,
        "by_source_switch": by_source_switch,
        "by_fallback_mode": by_fallback_mode,
        "storm_episodes": storm_episodes,
        "uncertainty_stratified": uncertainty_stratified,
        "spread_error_correlation": spread_corr,
    }


def build_gate_evidence(
    eval_summary: Dict[str, Any],
    *,
    availability_aware: bool = True,
    untouched_eval_period: bool = True,
) -> Dict[str, Any]:
    """Extract canonical PromotionGate evidence dictionary from an evaluate_forecast_value() summary."""
    overall = eval_summary["overall"]
    cont = overall["continuous"]
    unc = overall["uncertainty"]
    boot = overall.get("bootstrap_skill") or {}
    storm_grp = (eval_summary.get("by_regime") or {}).get("storm") or {}
    storm_cont = storm_grp.get("continuous") or {}
    sw_checked = "source_switched" in (eval_summary.get("by_source_switch") or {})
    far = (overall.get("storm_events") or {}).get("far")

    return {
        "eval_samples": int(overall.get("n") or 0),
        "skill_vs_persistence": cont.get("skill_vs_persistence"),
        "bootstrap_skill_ci_low": boot.get("ci_lower") if boot.get("ci_lower") is not None else boot.get("ci_low"),
        "bootstrap_skill_ci_high": boot.get("ci_upper") if boot.get("ci_upper") is not None else boot.get("ci_high"),
        "storm_samples": int(storm_grp.get("n") or 0),
        "storm_skill_vs_persistence": storm_cont.get("skill_vs_persistence"),
        "empirical_coverage": unc.get("empirical_coverage"),
        "mean_interval_width_nt": unc.get("mean_interval_width"),
        "winkler_score": unc.get("winkler_score"),
        "false_alarm_ratio": far,
        "availability_aware": availability_aware,
        "untouched_eval_period": untouched_eval_period,
        "source_switch_checked": sw_checked,
    }
