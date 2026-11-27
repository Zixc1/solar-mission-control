"""Continuous forecast verification metrics (MAE, RMSE, bias, Pearson r, skill vs persistence)."""

from __future__ import annotations

import math
from typing import Dict, Optional, Sequence

import numpy as np


def compute_continuous_metrics(
    predicted: Sequence[float],
    observed: Sequence[float],
    persistence: Optional[Sequence[float]] = None,
) -> Dict[str, Optional[float]]:
    n = min(len(predicted), len(observed))
    if n == 0:
        return {"n": 0, "mae": None, "rmse": None, "bias": None, "correlation": None, "skill_vs_persistence": None}
    p = np.asarray(predicted[:n], dtype=float)
    o = np.asarray(observed[:n], dtype=float)
    err = p - o
    mae = float(np.mean(np.abs(err)))
    rmse = float(np.sqrt(np.mean(err ** 2)))
    bias = float(np.mean(err))

    corr: Optional[float] = None
    if n >= 2 and float(np.std(p)) > 1e-12 and float(np.std(o)) > 1e-12:
        c = float(np.corrcoef(p, o)[0, 1])
        if math.isfinite(c):
            corr = round(c, 4)

    skill: Optional[float] = None
    if persistence is not None and len(persistence) >= n:
        pers = np.asarray(persistence[:n], dtype=float)
        pers_rmse = float(np.sqrt(np.mean((pers - o) ** 2)))
        if pers_rmse > 1e-12:
            skill = round(1.0 - (rmse / pers_rmse), 4)

    return {
        "n": int(n),
        "mae": round(mae, 3),
        "rmse": round(rmse, 3),
        "bias": round(bias, 3),
        "correlation": corr,
        "skill_vs_persistence": skill,
    }
