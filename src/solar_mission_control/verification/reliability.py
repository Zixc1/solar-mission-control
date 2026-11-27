"""Multi-level conformal reliability and guarded ROC screening diagnostics."""

from __future__ import annotations

from typing import Any, Dict, List, Sequence

from solar_mission_control.verification.conformal import (
    calibrate_split_conformal,
    evaluate_interval_coverage_and_width,
)


def multi_level_reliability(
    cal_pred: Sequence[float],
    cal_obs: Sequence[float],
    eval_pred: Sequence[float],
    eval_obs: Sequence[float],
    alphas: Sequence[float] = (0.32, 0.10, 0.05),
) -> List[Dict[str, Any]]:
    """Evaluate coverage and interval width across nominal confidence levels."""
    rows: List[Dict[str, Any]] = []
    for alpha in alphas:
        cal = calibrate_split_conformal(cal_pred, cal_obs, alpha=alpha)
        hw = cal.get("half_width")
        if not cal.get("available") or hw is None or not eval_pred:
            rows.append({"alpha": alpha, "nominal_coverage": round(1.0 - alpha, 2), "available": False})
            continue
        lows = [p - hw for p in eval_pred]
        highs = [p + hw for p in eval_pred]
        ev = evaluate_interval_coverage_and_width(eval_obs, lows, highs)
        rows.append({
            "alpha": alpha,
            "nominal_coverage": round(1.0 - alpha, 2),
            "available": True,
            "empirical_coverage": ev["empirical_coverage"],
            "mean_interval_width": ev["mean_interval_width"],
            "n": ev["n"],
        })
    return rows


def guarded_roc_auc(scores: Sequence[float], labels: Sequence[bool]) -> Dict[str, Any]:
    """Compute ROC AUC only when both positive and negative classes are present."""
    n = min(len(scores), len(labels))
    if n < 4:
        return {"available": False, "reason": "insufficient_samples", "auc": None}
    pos = [float(s) for s, y in zip(scores[:n], labels[:n]) if y]
    neg = [float(s) for s, y in zip(scores[:n], labels[:n]) if not y]
    if not pos or not neg:
        return {"available": False, "reason": "single_class_present", "auc": None}
    wins = 0.0
    for ps in pos:
        for ns in neg:
            if ps > ns:
                wins += 1.0
            elif ps == ns:
                wins += 0.5
    return {"available": True, "reason": "OK", "auc": round(wins / (len(pos) * len(neg)), 4), "n_pos": len(pos), "n_neg": len(neg)}
