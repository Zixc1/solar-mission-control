"""Split-conformal prediction interval calibration reporting both coverage AND interval width."""

from __future__ import annotations

import math
from typing import Dict, Optional, Sequence

import numpy as np


def calibrate_split_conformal(
    calibration_predicted: Sequence[float],
    calibration_observed: Sequence[float],
    alpha: float = 0.10,
) -> Dict[str, Optional[float]]:
    """Compute finite-sample split-conformal half-width q_{1-alpha} from calibration residuals."""
    n = min(len(calibration_predicted), len(calibration_observed))
    if n < 5:
        return {"available": False, "n": n, "alpha": alpha, "half_width": None, "interval_width": None}
    residuals = np.abs(np.asarray(calibration_predicted[:n], dtype=float) - np.asarray(calibration_observed[:n], dtype=float))
    level = min(1.0, math.ceil((n + 1) * (1.0 - alpha)) / n)
    q = float(np.quantile(residuals, level, method="higher"))
    return {
        "available": True,
        "n": n,
        "alpha": alpha,
        "target_coverage": round(1.0 - alpha, 4),
        "half_width": round(q, 3),
        "interval_width": round(2.0 * q, 3),
    }


def winkler_interval_score(
    observed: Sequence[float],
    lower: Sequence[float],
    upper: Sequence[float],
    *,
    alpha: float = 0.10,
) -> Optional[float]:
    """Compute mean Winkler/interval score (lower is better; strictly proper for central 1-alpha intervals)."""
    n = min(len(observed), len(lower), len(upper))
    if n == 0 or alpha <= 0.0 or alpha >= 1.0:
        return None
    o = np.asarray(observed[:n], dtype=float)
    lo = np.asarray(lower[:n], dtype=float)
    hi = np.asarray(upper[:n], dtype=float)
    width = hi - lo
    below = np.maximum(0.0, lo - o)
    above = np.maximum(0.0, o - hi)
    score = width + (2.0 / alpha) * (below + above)
    return round(float(np.mean(score)), 3)


def evaluate_interval_coverage_and_width(
    observed: Sequence[float],
    lower: Sequence[float],
    upper: Sequence[float],
    *,
    alpha: float = 0.10,
) -> Dict[str, Optional[float]]:
    """Evaluate empirical interval coverage, mean interval width, and Winkler score together."""
    n = min(len(observed), len(lower), len(upper))
    if n == 0:
        return {"n": 0, "empirical_coverage": None, "mean_interval_width": None, "winkler_score": None}
    o = np.asarray(observed[:n], dtype=float)
    lo = np.asarray(lower[:n], dtype=float)
    hi = np.asarray(upper[:n], dtype=float)
    covered = np.logical_and(o >= lo, o <= hi)
    widths = hi - lo
    return {
        "n": n,
        "empirical_coverage": round(float(np.mean(covered)), 4),
        "mean_interval_width": round(float(np.mean(widths)), 3),
        "winkler_score": winkler_interval_score(o, lo, hi, alpha=alpha),
    }
