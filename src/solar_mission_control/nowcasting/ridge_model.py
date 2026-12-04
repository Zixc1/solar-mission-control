"""Closed-form L2 Ridge regression Dst nowcaster trained strictly on causal pairs."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from typing import Dict, Optional, Sequence

import numpy as np

from solar_mission_control.nowcasting.features import HourlyFeatureVector


@dataclass(frozen=True)
class RidgeModelState:
    horizon_hours: int
    weights: tuple[float, ...]
    n_samples: int
    ridge_lambda: float = 10.0


def _feature_row(v: HourlyFeatureVector) -> list[float]:
    return [1.0, v.dst_nt, v.ey_mv_m, v.newell / 1000.0, v.speed_kms / 400.0, v.pdyn_npa]


def fit_ridge_dst(
    vectors: Sequence[HourlyFeatureVector],
    horizon_hours: int,
    ridge_lambda: float = 10.0,
    min_samples: int = 24,
) -> Optional[RidgeModelState]:
    """Fit L2-regularized linear model mapping hour t features to hour t+h Dst."""
    by_hr: Dict = {v.hour: v for v in vectors}
    x_rows = []
    y_vals = []
    for v in vectors:
        target = by_hr.get(v.hour + timedelta(hours=int(horizon_hours)))
        if target is None:
            continue
        x_rows.append(_feature_row(v))
        y_vals.append(target.dst_nt)

    if len(x_rows) < min_samples:
        return None
    X = np.asarray(x_rows, dtype=float)
    y = np.asarray(y_vals, dtype=float)
    reg = np.eye(X.shape[1]) * float(ridge_lambda)
    reg[0, 0] = 0.0  # do not penalize intercept
    w = np.linalg.solve(X.T @ X + reg, X.T @ y)
    return RidgeModelState(
        horizon_hours=int(horizon_hours),
        weights=tuple(float(c) for c in w),
        n_samples=len(x_rows),
        ridge_lambda=ridge_lambda,
    )


def predict_ridge_dst(model: RidgeModelState, current: HourlyFeatureVector) -> float:
    x = np.asarray(_feature_row(current), dtype=float)
    w = np.asarray(model.weights, dtype=float)
    pred = float(x @ w)
    return round(max(-600.0, min(100.0, pred)), 2)


def _dynamic_coupling_feature_row(v: HourlyFeatureVector) -> list[float]:
    return [
        1.0,
        v.dst_nt,
        v.ey_mv_m,
        v.newell / 1000.0,
        v.speed_kms / 400.0,
        v.pdyn_npa,
        v.southward_bz5_hours_6h,
        v.southward_bz10_hours_6h,
        v.cum_newell_6h / 5000.0,
        v.cum_ey_pos_6h / 10.0,
        v.speed_std_6h / 100.0,
    ]


def fit_dynamic_coupling_ridge_dst(
    vectors: Sequence[HourlyFeatureVector],
    horizon_hours: int,
    ridge_lambda: float = 25.0,
    min_samples: int = 24,
) -> Optional[RidgeModelState]:
    """Fit L2 Ridge model incorporating prolonged southward IMF, cumulative energy, and speed variability."""
    by_hr: Dict = {v.hour: v for v in vectors}
    x_rows = []
    y_vals = []
    for v in vectors:
        target = by_hr.get(v.hour + timedelta(hours=int(horizon_hours)))
        if target is None:
            continue
        x_rows.append(_dynamic_coupling_feature_row(v))
        y_vals.append(target.dst_nt)

    if len(x_rows) < min_samples:
        return None
    X = np.asarray(x_rows, dtype=float)
    y = np.asarray(y_vals, dtype=float)
    reg = np.eye(X.shape[1]) * float(ridge_lambda)
    reg[0, 0] = 0.0
    w = np.linalg.solve(X.T @ X + reg, X.T @ y)
    return RidgeModelState(
        horizon_hours=int(horizon_hours),
        weights=tuple(float(c) for c in w),
        n_samples=len(x_rows),
        ridge_lambda=ridge_lambda,
    )


def predict_dynamic_coupling_ridge_dst(model: RidgeModelState, current: HourlyFeatureVector) -> float:
    x = np.asarray(_dynamic_coupling_feature_row(current), dtype=float)
    w = np.asarray(model.weights, dtype=float)
    pred = float(x @ w)
    return round(max(-600.0, min(100.0, pred)), 2)
