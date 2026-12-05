"""Train a causal Dst model on the frozen train/calibration split, export to ONNX, and optionally score on untouched holdout."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import timedelta
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = REPO_ROOT / "src"
for _p in (str(REPO_ROOT), str(SRC_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from solar_mission_control.config.loader import load_config  # noqa: E402
from solar_mission_control.domain.enums import ModelLifecycleStage  # noqa: E402
from solar_mission_control.nowcasting.features import HourlyFeatureVector, build_hourly_features  # noqa: E402
from solar_mission_control.nowcasting.onnx_export import export_linear_dst_onnx, export_mlp_dst_onnx  # noqa: E402
from solar_mission_control.nowcasting.onnx_model import (  # noqa: E402
    ONNX_FEATURES_11,
    ONNX_FEATURES_6,
    OnnxNowcastMember,
    build_onnx_feature_vector,
)
from solar_mission_control.nowcasting.shadow import ShadowCandidateSpec, issue_candidate_forecast  # noqa: E402
from solar_mission_control.processing.l1_selection import L1SourceSelection  # noqa: E402
from solar_mission_control.processing.timestamps import parse_utc_timestamp  # noqa: E402
from solar_mission_control.verification.conformal import calibrate_split_conformal  # noqa: E402
from solar_mission_control.verification.forecast_value import build_gate_evidence, evaluate_forecast_value  # noqa: E402
from solar_mission_control.verification.promotion_gate import PromotionCriteria, evaluate_promotion_gate  # noqa: E402
from tools.run_v62_forecast_evaluation import _load_frozen_dataset, _rows_to_telemetry  # noqa: E402


def _build_causal_xy(
    vectors: Sequence[HourlyFeatureVector],
    horizons: Sequence[int],
    feature_dim: int,
) -> Tuple[np.ndarray, np.ndarray]:
    by_hr = {v.hour: v for v in vectors}
    x_rows: List[List[float]] = []
    y_vals: List[float] = []
    for v in vectors:
        for h in horizons:
            target = by_hr.get(v.hour + timedelta(hours=int(h)))
            if target is None:
                continue
            x_rows.append(build_onnx_feature_vector(v, int(h), expected_dim=feature_dim))
            y_vals.append(float(target.dst_nt))
    return np.asarray(x_rows, dtype=np.float64), np.asarray(y_vals, dtype=np.float64)


def _fit_standardized_ridge(
    X: np.ndarray,
    y: np.ndarray,
    ridge_lambda: float,
) -> Tuple[np.ndarray, float]:
    """Fit L2 Ridge on standardized features and fold scaling back into raw-feature weights + bias."""
    mu = np.mean(X, axis=0)
    sigma = np.std(X, axis=0)
    sigma = np.where(sigma < 1e-6, 1.0, sigma)
    Xs = (X - mu) / sigma
    Xd = np.column_stack([np.ones(len(Xs), dtype=np.float64), Xs])
    reg = np.eye(Xd.shape[1], dtype=np.float64) * float(ridge_lambda)
    reg[0, 0] = 0.0
    theta = np.linalg.solve(Xd.T @ Xd + reg, Xd.T @ y)
    b_std = float(theta[0])
    w_std = theta[1:]
    w_raw = w_std / sigma
    b_raw = b_std - float(np.sum(w_raw * mu))
    return w_raw.astype(np.float32), float(b_raw)


def _fit_numpy_mlp(
    X: np.ndarray,
    y: np.ndarray,
    *,
    hidden_dim: int = 16,
    epochs: int = 400,
    lr: float = 0.01,
    l2: float = 1e-3,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Train a tiny 1-hidden-layer ReLU MLP in pure NumPy and fold input scaling into W1/b1."""
    mu = np.mean(X, axis=0)
    sigma = np.std(X, axis=0)
    sigma = np.where(sigma < 1e-6, 1.0, sigma)
    Xs = (X - mu) / sigma

    rng = np.random.default_rng(42)
    in_dim = int(X.shape[1])
    w1_s = rng.normal(0.0, np.sqrt(2.0 / in_dim), size=(in_dim, hidden_dim))
    b1_s = np.zeros(hidden_dim, dtype=np.float64)
    w2 = rng.normal(0.0, np.sqrt(1.0 / hidden_dim), size=(hidden_dim, 1))
    b2 = np.array([float(np.mean(y))], dtype=np.float64)

    n = float(len(Xs))
    for _ in range(epochs):
        h_pre = Xs @ w1_s + b1_s
        h_act = np.maximum(0.0, h_pre)
        pred = (h_act @ w2 + b2).ravel()
        err = (pred - y) / n
        grad_w2 = h_act.T @ err[:, None] + l2 * w2
        grad_b2 = np.array([np.sum(err)], dtype=np.float64)
        grad_h = (err[:, None] @ w2.T) * (h_pre > 0.0)
        grad_w1 = Xs.T @ grad_h + l2 * w1_s
        grad_b1 = np.sum(grad_h, axis=0)

        w2 -= lr * grad_w2
        b2 -= lr * grad_b2
        w1_s -= lr * grad_w1
        b1_s -= lr * grad_b1

    # Fold input standardization (x - mu) / sigma into raw W1 and b1
    w1_raw = (w1_s / sigma[:, None]).astype(np.float32)
    b1_raw = (b1_s - (mu / sigma) @ w1_s).astype(np.float32)
    return w1_raw, b1_raw, w2.astype(np.float32), b2.astype(np.float32)


def _evaluate_on_holdout(
    onnx_member: OnnxNowcastMember,
    manifest: Dict[str, Any],
    records: List[Dict[str, Any]],
) -> Dict[str, Any]:
    cfg = load_config()
    horizons = tuple(int(h) for h in cfg.nowcasting.horizons_hours)
    train_end = int(manifest["splits"]["train_calibration"]["end_idx"])
    eval_start = int(manifest["splits"]["untouched_eval"]["start_idx"])
    eval_end = int(manifest["splits"]["untouched_eval"]["end_idx"])

    cal_start = max(24, train_end - 120)
    cal_preds: Dict[str, Dict[int, List[float]]] = {
        "smc_onnx_only": {h: [] for h in horizons},
        "smc_phys_onnx": {h: [] for h in horizons},
    }
    cal_obs: Dict[str, Dict[int, List[float]]] = {
        "smc_onnx_only": {h: [] for h in horizons},
        "smc_phys_onnx": {h: [] for h in horizons},
    }
    specs = [
        ShadowCandidateSpec("smc_onnx_only", "6.2.0-onnx", "onnx_only", "Pure ONNX Dst candidate", "onnx_only"),
        ShadowCandidateSpec("smc_phys_onnx", "6.2.0-onnx", "phys_onnx", "65% Physical + 35% ONNX blend", "phys_onnx"),
    ]
    clim_mean = float(np.mean([float(records[i]["provisional_dst_nt"]) for i in range(train_end + 1)]))

    for idx in range(cal_start, train_end + 1):
        row = records[idx]
        sw_win, dst_win, kp_win = _rows_to_telemetry(records, up_to_idx=idx)
        sel = L1SourceSelection(str(row["l1_source"]), "frozen_eval", "frozen_dataset")
        issued_dt = parse_utc_timestamp(row["timestamp"])
        assert issued_dt is not None
        for spec in specs:
            iss, _ = issue_candidate_forecast(
                config=cfg,
                spec=spec,
                solar_wind=sw_win,
                dst=dst_win,
                kp=kp_win,
                l1_selection=sel,
                onnx_member=onnx_member,
                climatology_mean_dst=clim_mean,
                input_quality=str(row["input_quality"]),
                reference_time=issued_dt,
            )
            for h in horizons:
                if idx + h > train_end:
                    continue
                p_obj = iss.predictions.get(f"{h}h")
                if p_obj and p_obj.dst_nt is not None:
                    cal_preds[spec.model_id][h].append(float(p_obj.dst_nt))
                    cal_obs[spec.model_id][h].append(float(records[idx + h]["provisional_dst_nt"]))

    conformal_by_model: Dict[str, Dict[int, float]] = {}
    for mid in cal_preds:
        conformal_by_model[mid] = {}
        for h in horizons:
            cal_out = calibrate_split_conformal(cal_preds[mid][h], cal_obs[mid][h], alpha=0.10)
            conformal_by_model[mid][h] = float(cal_out["half_width"]) if (cal_out.get("available") and cal_out.get("half_width") is not None) else 25.0

    prov_by_model: Dict[str, List[Dict[str, Any]]] = {s.model_id: [] for s in specs}
    for idx in range(eval_start, eval_end + 1):
        row = records[idx]
        sw_win, dst_win, kp_win = _rows_to_telemetry(records, up_to_idx=idx)
        sel = L1SourceSelection(str(row["l1_source"]), "frozen_eval", "frozen_dataset")
        issued_dt = parse_utc_timestamp(row["timestamp"])
        assert issued_dt is not None
        pers_val = float(row["provisional_dst_nt"])
        for spec in specs:
            iss, fb_mode = issue_candidate_forecast(
                config=cfg,
                spec=spec,
                solar_wind=sw_win,
                dst=dst_win,
                kp=kp_win,
                l1_selection=sel,
                conformal_half_widths=conformal_by_model.get(spec.model_id),
                onnx_member=onnx_member,
                climatology_mean_dst=clim_mean,
                input_quality=str(row["input_quality"]),
                reference_time=issued_dt,
            )
            for h in horizons:
                if idx + h > eval_end:
                    continue
                t_row = records[idx + h]
                if t_row["availability_status"] != "KNOWN":
                    continue
                p_obj = iss.predictions.get(f"{h}h")
                if p_obj is None or p_obj.dst_nt is None:
                    continue
                prov_by_model[spec.model_id].append({
                    "model_id": spec.model_id,
                    "horizon_hours": h,
                    "issued_at": iss.issued_at,
                    "target_start": p_obj.target_start,
                    "predicted_dst_nt": float(p_obj.dst_nt),
                    "observed_dst_nt": float(t_row["provisional_dst_nt"]),
                    "persistence_dst_nt": pers_val,
                    "climatology_dst_nt": round(clim_mean, 2),
                    "lower_nt": p_obj.conformal_lower_nt,
                    "upper_nt": p_obj.conformal_upper_nt,
                    "ensemble_spread_nt": p_obj.ensemble_spread_nt,
                    "input_quality": str(row["input_quality"]),
                    "source_switched": bool(row["source_switched"]),
                    "l1_source": str(row["l1_source"]),
                    "fallback_mode": fb_mode,
                })

    gate_raw = manifest["predeclared_release_gate"]
    criteria = PromotionCriteria(
        min_eval_samples=int(gate_raw["min_eval_samples"]),
        min_skill_vs_persistence=float(gate_raw["min_skill_vs_persistence"]),
        min_storm_samples=int(gate_raw["min_storm_samples"]),
        min_storm_skill_vs_persistence=float(gate_raw["min_storm_skill_vs_persistence"]),
        min_interval_coverage=float(gate_raw["min_interval_coverage"]),
        max_interval_width_nt=float(gate_raw["max_interval_width_nt"]),
        max_false_alarm_ratio=float(gate_raw["max_false_alarm_ratio"]),
        require_positive_bootstrap_ci_lower=bool(gate_raw["require_positive_bootstrap_ci_lower"]),
        require_untouched_eval_period=bool(gate_raw["require_untouched_eval_period"]),
        require_availability_aware=bool(gate_raw["require_availability_aware"]),
        require_source_switch_checked=bool(gate_raw["require_source_switch_checked"]),
    )

    out: Dict[str, Any] = {}
    for spec in specs:
        summary = evaluate_forecast_value(prov_by_model[spec.model_id], truth_mode="as_known_then", alpha=0.10)
        ev = build_gate_evidence(summary, availability_aware=True, untouched_eval_period=True)
        gate = evaluate_promotion_gate(ev, criteria)
        out[spec.model_id] = {
            "overall": summary["overall"],
            "passed": gate.passed,
            "failures": list(gate.failures),
        }
    return out


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Train a causal Dst model on frozen v6.2 train split and export ONNX.")
    parser.add_argument("--dataset-dir", type=Path, default=REPO_ROOT / "datasets" / "v6_2_eval")
    parser.add_argument("--output", type=Path, required=True, help="Destination .onnx path")
    parser.add_argument("--feature-set", type=int, choices=(6, 11), default=11)
    parser.add_argument("--arch", choices=("linear", "mlp"), default="linear")
    parser.add_argument("--ridge-lambda", type=float, default=25.0)
    parser.add_argument("--evaluate-holdout", action="store_true")
    args = parser.parse_args(argv)

    manifest, records = _load_frozen_dataset(args.dataset_dir)
    cfg = load_config()
    horizons = tuple(int(h) for h in cfg.nowcasting.horizons_hours)
    train_end = int(manifest["splits"]["train_calibration"]["end_idx"])

    sw_tr, dst_tr, kp_tr = _rows_to_telemetry(records, up_to_idx=train_end)
    vectors = build_hourly_features(sw_tr, dst_tr, kp_tr)
    X, y = _build_causal_xy(vectors, horizons, args.feature_set)
    if len(X) < 24:
        raise RuntimeError(f"Insufficient causal training pairs: {len(X)}")

    if args.arch == "mlp":
        w1, b1, w2, b2 = _fit_numpy_mlp(X, y)
        out_path = export_mlp_dst_onnx(w1, b1, w2, b2, args.output)
        np_preds = np.clip((np.maximum(0.0, X.astype(np.float32) @ w1 + b1) @ w2 + b2).ravel(), -600.0, 100.0)
    else:
        w, b = _fit_standardized_ridge(X, y, args.ridge_lambda)
        out_path = export_linear_dst_onnx(w, b, args.output)
        np_preds = np.clip((X.astype(np.float32) @ w + np.float32(b)).ravel(), -600.0, 100.0)

    onnx_member = OnnxNowcastMember(out_path)
    max_parity_err = None
    if onnx_member.available:
        errs = []
        for idx in range(min(25, len(X))):
            ort_val = onnx_member.predict(X[idx].tolist())
            if ort_val is not None:
                errs.append(abs(float(ort_val) - round(float(np_preds[idx]), 2)))
        max_parity_err = round(max(errs), 4) if errs else None

    sha256 = hashlib.sha256(out_path.read_bytes()).hexdigest()
    meta: Dict[str, Any] = {
        "model_path": str(out_path),
        "sha256": sha256,
        "arch": args.arch,
        "feature_dim": args.feature_set,
        "feature_names": list(ONNX_FEATURES_11 if args.feature_set == 11 else ONNX_FEATURES_6),
        "train_split_end_idx": train_end,
        "train_pairs": int(len(X)),
        "onnxruntime_available": onnx_member.available,
        "max_parity_error_nt": max_parity_err,
    }
    if args.evaluate_holdout and onnx_member.available:
        meta["holdout_evaluation"] = _evaluate_on_holdout(onnx_member, manifest, records)

    meta_path = out_path.with_suffix(".metadata.json")
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(json.dumps(meta, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
