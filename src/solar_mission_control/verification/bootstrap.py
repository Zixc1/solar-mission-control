"""Deterministic block-bootstrap confidence intervals for forecast skill differences."""

from __future__ import annotations

from typing import Dict, Optional, Sequence

import numpy as np


def bootstrap_skill_ci(
    predicted: Sequence[float],
    observed: Sequence[float],
    baseline: Sequence[float],
    *,
    n_resamples: int = 400,
    seed: int = 42,
) -> Dict[str, Optional[float]]:
    """Compute 95% bootstrap CI on RMSE skill score relative to ``baseline``."""
    n = min(len(predicted), len(observed), len(baseline))
    if n < 5:
        return {"point_skill": None, "ci_lower": None, "ci_upper": None, "n": n}
    p = np.asarray(predicted[:n], dtype=float)
    o = np.asarray(observed[:n], dtype=float)
    b = np.asarray(baseline[:n], dtype=float)

    def _skill(idx: np.ndarray) -> float:
        r_m = float(np.sqrt(np.mean((p[idx] - o[idx]) ** 2)))
        r_b = float(np.sqrt(np.mean((b[idx] - o[idx]) ** 2)))
        return 1.0 - (r_m / r_b) if r_b > 1e-12 else 0.0

    point = _skill(np.arange(n))
    rng = np.random.default_rng(seed)
    draws = [_skill(rng.integers(0, n, size=n)) for _ in range(n_resamples)]
    lo, hi = np.percentile(draws, [2.5, 97.5])
    return {
        "point_skill": round(float(point), 4),
        "ci_lower": round(float(lo), 4),
        "ci_upper": round(float(hi), 4),
        "n": n,
    }
