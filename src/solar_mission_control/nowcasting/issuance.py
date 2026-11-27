"""Reproducible ForecastIssuance factory linking inputs, config hash, and target semantics."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Dict, Optional, Sequence

from solar_mission_control.config.models import AppConfig
from solar_mission_control.core.clock import ensure_utc, utcnow
from solar_mission_control.core.constants import ENSEMBLE_SPREAD_INTERPRETATION
from solar_mission_control.domain.enums import TargetSemantics
from solar_mission_control.domain.forecasts import ForecastHorizonPrediction, ForecastIssuance
from solar_mission_control.domain.telemetry import DstObservation, KpObservation, SolarWindData
from solar_mission_control.nowcasting.ensemble_diagnostics import combine_real_members
from solar_mission_control.nowcasting.features import HourlyFeatureVector, build_hourly_features
from solar_mission_control.nowcasting.input_sensitivity import compute_input_sensitivity
from solar_mission_control.nowcasting.model_registry import ModelRecord
from solar_mission_control.nowcasting.onnx_model import OnnxNowcastMember
from solar_mission_control.nowcasting.physical_model import dst_to_kp_estimate, predict_dst_physical
from solar_mission_control.nowcasting.ridge_model import fit_ridge_dst, predict_ridge_dst
from solar_mission_control.nowcasting.target_intervals import dst_hourly_target, kp_future_complete_interval
from solar_mission_control.processing.l1_consensus import L1ConsensusDiagnostics
from solar_mission_control.processing.l1_selection import L1SourceSelection


def compute_input_snapshot_id(
    latest_sw_ts: Optional[str],
    latest_dst_ts: Optional[str],
    selected_l1_source: Optional[str],
    inputs: Dict[str, Optional[float]],
) -> str:
    payload = {
        "latest_sw_ts": latest_sw_ts,
        "latest_dst_ts": latest_dst_ts,
        "selected_l1_source": selected_l1_source,
        "inputs": inputs,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()[:32]


def build_forecast_issuance(
    *,
    config: AppConfig,
    model_record: ModelRecord,
    solar_wind: Sequence[SolarWindData],
    dst: Sequence[DstObservation],
    kp: Sequence[KpObservation],
    l1_selection: L1SourceSelection,
    l1_consensus: Optional[L1ConsensusDiagnostics] = None,
    conformal_half_widths: Optional[Dict[int, float]] = None,
    reference_time: Optional[datetime] = None,
) -> ForecastIssuance:
    """Generate a deterministic, fully attributed ForecastIssuance from archived inputs."""
    issued = ensure_utc(reference_time) if reference_time is not None else utcnow()
    cfg_hash = config.configuration_hash()[:32]

    selected_sw = (
        [s for s in solar_wind if s.source == l1_selection.selected_source]
        if l1_selection.selected_source
        else list(solar_wind)
    )
    vectors = build_hourly_features(selected_sw or solar_wind, dst, kp)
    if not vectors:
        return ForecastIssuance(
            forecast_id=f"fc-unavail-{issued.strftime('%Y%m%dT%H%M%SZ')}",
            available=False,
            model_id=model_record.model_id,
            model_version=model_record.model_version,
            model_stage=model_record.stage.value,
            configuration_hash=cfg_hash,
            input_snapshot_id="unavailable",
            issued_at=issued.isoformat(),
            target_start=issued.isoformat(),
            target_end=issued.isoformat(),
            target_semantics=TargetSemantics.DST_HOURLY_POINT.value,
            selected_l1_source=l1_selection.selected_source,
            selection_reason=l1_selection.selection_reason,
            reason="Insufficient aligned L1 solar wind and Dst history for nowcast",
        )

    latest: HourlyFeatureVector = vectors[-1]
    inputs_dict: Dict[str, Optional[float]] = {
        "speed_kms": round(latest.speed_kms, 2),
        "density_cc": round(latest.density_cc, 2),
        "bz_nt": round(latest.bz_nt, 2),
        "by_nt": round(latest.by_nt, 2),
        "pdyn_npa": round(latest.pdyn_npa, 2),
        "ey_mv_m": round(latest.ey_mv_m, 3),
        "newell_coupling": round(latest.newell, 1),
        "dst_nt": round(latest.dst_nt, 2),
        "kp": round(latest.kp, 2) if latest.kp is not None else None,
    }
    snap_id = compute_input_snapshot_id(
        latest.hour.isoformat(),
        latest.hour.isoformat(),
        l1_selection.selected_source,
        inputs_dict,
    )
    fc_id = hashlib.sha256(
        f"{model_record.model_id}:{model_record.model_version}:{cfg_hash}:{snap_id}:{issued.isoformat()}".encode("utf-8")
    ).hexdigest()[:24]

    onnx_member = OnnxNowcastMember(config.nowcasting.onnx_model_path) if config.nowcasting.onnx_model_path else None
    predictions: Dict[str, ForecastHorizonPrediction] = {}

    for h in config.nowcasting.horizons_hours:
        h_int = int(h)
        members: Dict[str, float] = {
            "physical": predict_dst_physical(latest.dst_nt, latest.ey_mv_m, latest.pdyn_npa, h_int),
            "persistence": round(latest.dst_nt, 2),
        }
        ridge = fit_ridge_dst(vectors, h_int, min_samples=max(12, min(config.nowcasting.min_training_samples, 24)))
        if ridge is not None:
            members["ridge"] = predict_ridge_dst(ridge, latest)
        if onnx_member is not None and onnx_member.available:
            onnx_pred = onnx_member.predict([latest.dst_nt, latest.ey_mv_m, latest.newell, latest.speed_kms, latest.pdyn_npa, float(h_int)])
            if onnx_pred is not None:
                members["onnx"] = onnx_pred

        ens = combine_real_members(members)
        dst_ti = dst_hourly_target(issued, h_int)
        kp_ti = kp_future_complete_interval(issued, h_int)
        kp_est = dst_to_kp_estimate(ens.mean_nt, latest.newell)

        hw = (conformal_half_widths or {}).get(h_int)
        conf_lo = round(ens.mean_nt - hw, 2) if hw is not None else None
        conf_hi = round(ens.mean_nt + hw, 2) if hw is not None else None

        predictions[f"{h_int}h"] = ForecastHorizonPrediction(
            horizon_hours=h_int,
            target_start=dst_ti.target_start.isoformat(),
            target_end=dst_ti.target_end.isoformat(),
            target_semantics=dst_ti.semantics,
            dst_nt=ens.mean_nt,
            kp_estimate=kp_est,
            kp_target_semantics=kp_ti.semantics,
            ensemble_mean_minus_std_nt=ens.mean_minus_std_nt,
            ensemble_mean_plus_std_nt=ens.mean_plus_std_nt,
            ensemble_spread_nt=ens.std_nt,
            ensemble_spread_interpretation=ENSEMBLE_SPREAD_INTERPRETATION,
            conformal_lower_nt=conf_lo,
            conformal_upper_nt=conf_hi,
            conformal_alpha=0.10 if hw is not None else None,
            member_predictions_nt=ens.member_predictions_nt,
        )

    first_h = min(config.nowcasting.horizons_hours)
    last_h = max(config.nowcasting.horizons_hours)
    sensitivity = compute_input_sensitivity(
        current_dst_nt=latest.dst_nt,
        speed_kms=latest.speed_kms,
        bz_nt=latest.bz_nt,
        pdyn_npa=latest.pdyn_npa,
        horizon_hours=first_h,
        l1_consensus=l1_consensus,
    )

    return ForecastIssuance(
        forecast_id=fc_id,
        available=True,
        model_id=model_record.model_id,
        model_version=model_record.model_version,
        model_stage=model_record.stage.value,
        configuration_hash=cfg_hash,
        input_snapshot_id=snap_id,
        issued_at=issued.isoformat(),
        target_start=predictions[f"{first_h}h"].target_start,
        target_end=predictions[f"{last_h}h"].target_end,
        target_semantics=TargetSemantics.DST_HOURLY_POINT.value,
        selected_l1_source=l1_selection.selected_source,
        selection_reason=l1_selection.selection_reason,
        inputs=inputs_dict,
        predictions=predictions,
        ensemble_spread_interpretation=ENSEMBLE_SPREAD_INTERPRETATION,
        input_sensitivity=sensitivity,
    )
