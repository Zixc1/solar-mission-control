"""Prospective shadow evaluation for candidate nowcasting models (non-intrusive to operational output)."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple

from solar_mission_control.config.models import AppConfig
from solar_mission_control.core.clock import ensure_utc, utcnow
from solar_mission_control.core.constants import ENSEMBLE_SPREAD_INTERPRETATION
from solar_mission_control.domain.enums import ModelLifecycleStage, TargetSemantics
from solar_mission_control.domain.forecasts import ForecastHorizonPrediction, ForecastIssuance
from solar_mission_control.domain.telemetry import DstObservation, KpObservation, SolarWindData
from solar_mission_control.nowcasting.ensemble_diagnostics import combine_real_members
from solar_mission_control.nowcasting.features import HourlyFeatureVector, build_hourly_features
from solar_mission_control.nowcasting.issuance import compute_input_snapshot_id
from solar_mission_control.nowcasting.model_registry import ModelRecord
from solar_mission_control.nowcasting.onnx_model import OnnxNowcastMember
from solar_mission_control.nowcasting.physical_model import dst_to_kp_estimate, predict_dst_physical
from solar_mission_control.nowcasting.ridge_model import (
    RidgeModelState,
    fit_dynamic_coupling_ridge_dst,
    fit_ridge_dst,
    predict_dynamic_coupling_ridge_dst,
    predict_ridge_dst,
)
from solar_mission_control.nowcasting.target_intervals import dst_hourly_target, kp_future_complete_interval
from solar_mission_control.processing.l1_selection import L1SourceSelection


@dataclass(frozen=True)
class ShadowCandidateSpec:
    model_id: str
    model_version: str
    family: str
    description: str
    mode: str  # operational_ensemble | phys_ridge | physical_only | ridge_only | persistence | climatology
    stage: ModelLifecycleStage = ModelLifecycleStage.SHADOW


def issue_candidate_forecast(
    *,
    config: AppConfig,
    spec: ShadowCandidateSpec,
    solar_wind: Sequence[SolarWindData],
    dst: Sequence[DstObservation],
    kp: Sequence[KpObservation],
    l1_selection: L1SourceSelection,
    conformal_half_widths: Optional[Dict[int, float]] = None,
    pretrained_ridge_by_horizon: Optional[Dict[int, RidgeModelState]] = None,
    onnx_member: Optional[OnnxNowcastMember] = None,
    climatology_mean_dst: float = -15.0,
    input_quality: str = "VALID",
    reference_time: Optional[datetime] = None,
) -> Tuple[ForecastIssuance, str]:
    """Issue a prospective candidate forecast without mutating operational state; returns ``(issuance, fallback_mode)``."""
    issued = ensure_utc(reference_time) if reference_time is not None else utcnow()
    cfg_hash = config.configuration_hash()[:32]
    selected_sw = (
        [s for s in solar_wind if s.source == l1_selection.selected_source]
        if l1_selection.selected_source
        else list(solar_wind)
    )
    vectors = build_hourly_features(selected_sw or solar_wind, dst, kp)
    if not vectors:
        return (
            ForecastIssuance(
                forecast_id=f"fc-unavail-{spec.model_id}-{issued.strftime('%Y%m%dT%H%M%SZ')}",
                available=False,
                model_id=spec.model_id,
                model_version=spec.model_version,
                model_stage=spec.stage.value,
                configuration_hash=cfg_hash,
                input_snapshot_id="unavailable",
                issued_at=issued.isoformat(),
                target_start=issued.isoformat(),
                target_end=issued.isoformat(),
                target_semantics=TargetSemantics.DST_HOURLY_POINT.value,
                selected_l1_source=l1_selection.selected_source,
                selection_reason=l1_selection.selection_reason,
                reason="Insufficient aligned L1 solar wind and Dst history for candidate nowcast",
            ),
            "unavailable",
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
    if spec.mode == "dynamic_coupling_ridge":
        inputs_dict.update({
            "southward_bz5_hours_6h": round(latest.southward_bz5_hours_6h, 2),
            "southward_bz10_hours_6h": round(latest.southward_bz10_hours_6h, 2),
            "cum_newell_6h": round(latest.cum_newell_6h, 1),
            "cum_ey_pos_6h": round(latest.cum_ey_pos_6h, 3),
            "speed_std_6h": round(latest.speed_std_6h, 2),
        })
    snap_id = compute_input_snapshot_id(
        latest.hour.isoformat(),
        latest.hour.isoformat(),
        l1_selection.selected_source,
        inputs_dict,
    )
    fc_id = hashlib.sha256(
        f"{spec.model_id}:{spec.model_version}:{cfg_hash}:{snap_id}:{issued.isoformat()}".encode("utf-8")
    ).hexdigest()[:24]

    l1_degraded = str(input_quality).upper() == "DEGRADED_GAP"
    fallback_mode = "normal"
    predictions: Dict[str, ForecastHorizonPrediction] = {}

    for h in config.nowcasting.horizons_hours:
        h_int = int(h)
        pers_val = round(latest.dst_nt, 2)
        phys_val = predict_dst_physical(latest.dst_nt, latest.ey_mv_m, latest.pdyn_npa, h_int)

        ridge_state = (pretrained_ridge_by_horizon or {}).get(h_int)
        if ridge_state is None:
            ridge_state = fit_ridge_dst(
                vectors,
                h_int,
                min_samples=max(12, min(config.nowcasting.min_training_samples, 24)),
            )
        ridge_val = predict_ridge_dst(ridge_state, latest) if ridge_state is not None else None

        members: Dict[str, float] = {}
        if spec.mode == "persistence":
            point = pers_val
            members = {"persistence": pers_val}
            fallback_mode = "persistence_baseline"
        elif spec.mode == "climatology":
            point = round(float(climatology_mean_dst), 2)
            members = {"climatology": point}
            fallback_mode = "climatology_baseline"
        elif l1_degraded:
            # Fail-safe fallback when L1 plasma/IMF feed is in a degraded telemetry gap
            point = pers_val
            members = {"persistence": pers_val}
            fallback_mode = "persistence_only_fallback"
        elif spec.mode == "physical_only":
            point = phys_val
            members = {"physical": phys_val}
            fallback_mode = "single_member_physical"
        elif spec.mode == "dynamic_coupling_ridge":
            dyn_state = fit_dynamic_coupling_ridge_dst(
                vectors,
                h_int,
                min_samples=max(12, min(config.nowcasting.min_training_samples, 24)),
            )
            if dyn_state is not None:
                point = predict_dynamic_coupling_ridge_dst(dyn_state, latest)
                members = {"dynamic_coupling_ridge": point}
                fallback_mode = "dynamic_coupling_ridge"
            else:
                point = pers_val
                members = {"persistence": pers_val}
                fallback_mode = "persistence_only_fallback"
        elif spec.mode == "onnx_only":
            onnx_val = onnx_member.predict_from_vector(latest, h_int) if (onnx_member is not None and onnx_member.available) else None
            if onnx_val is not None:
                point = onnx_val
                members = {"onnx": onnx_val}
                fallback_mode = "single_member_onnx"
            else:
                point = pers_val
                members = {"persistence": pers_val}
                fallback_mode = "persistence_only_fallback"
        elif spec.mode == "phys_onnx":
            onnx_val = onnx_member.predict_from_vector(latest, h_int) if (onnx_member is not None and onnx_member.available) else None
            if onnx_val is not None:
                point = round(0.65 * phys_val + 0.35 * onnx_val, 2)
                members = {"physical": phys_val, "onnx": onnx_val}
                fallback_mode = "phys_onnx_blend"
            else:
                point = phys_val
                members = {"physical": phys_val}
                fallback_mode = "single_member_physical"
        elif spec.mode == "ridge_only":
            if ridge_val is not None:
                point = ridge_val
                members = {"ridge": ridge_val}
                fallback_mode = "single_member_ridge"
            else:
                point = pers_val
                members = {"persistence": pers_val}
                fallback_mode = "persistence_only_fallback"
        elif spec.mode == "phys_ridge":
            if ridge_val is not None:
                point = round(0.65 * phys_val + 0.35 * ridge_val, 2)
                members = {"physical": phys_val, "ridge": ridge_val}
                fallback_mode = "phys_ridge_blend"
            else:
                point = phys_val
                members = {"physical": phys_val}
                fallback_mode = "single_member_physical"
        else:
            # operational_ensemble
            members = {"physical": phys_val, "persistence": pers_val}
            if ridge_val is not None:
                members["ridge"] = ridge_val
                fallback_mode = "full_ensemble"
            else:
                fallback_mode = "physical_plus_persistence_fallback"
            ens_tmp = combine_real_members(members)
            point = ens_tmp.mean_nt

        ens = combine_real_members(members)
        dst_ti = dst_hourly_target(issued, h_int)
        kp_ti = kp_future_complete_interval(issued, h_int)
        kp_est = dst_to_kp_estimate(point, latest.newell)

        hw = (conformal_half_widths or {}).get(h_int)
        conf_lo = round(point - hw, 2) if hw is not None else None
        conf_hi = round(point + hw, 2) if hw is not None else None

        predictions[f"{h_int}h"] = ForecastHorizonPrediction(
            horizon_hours=h_int,
            target_start=dst_ti.target_start.isoformat(),
            target_end=dst_ti.target_end.isoformat(),
            target_semantics=dst_ti.semantics,
            dst_nt=point,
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
    issuance = ForecastIssuance(
        forecast_id=fc_id,
        available=True,
        model_id=spec.model_id,
        model_version=spec.model_version,
        model_stage=spec.stage.value,
        configuration_hash=cfg_hash,
        input_snapshot_id=snap_id,
        issued_at=issued.isoformat(),
        target_start=predictions[f"{first_h}h"].target_start,
        target_end=predictions[f"{last_h}h"].target_end,
        target_semantics=TargetSemantics.DST_HOURLY_POINT.value,
        selected_l1_source=l1_selection.selected_source,
        selection_reason=l1_selection.selection_reason,
        predictions=predictions,
        inputs=inputs_dict,
    )
    return issuance, fallback_mode


class ShadowEvaluator:
    """Runs prospective shadow candidates alongside the operational model without altering live outputs."""

    def __init__(self, config: AppConfig, candidates: Sequence[ShadowCandidateSpec]) -> None:
        self.config = config
        self.candidates = list(candidates)

    def evaluate_step(
        self,
        *,
        solar_wind: Sequence[SolarWindData],
        dst: Sequence[DstObservation],
        kp: Sequence[KpObservation],
        l1_selection: L1SourceSelection,
        conformal_by_model: Optional[Dict[str, Dict[int, float]]] = None,
        pretrained_ridge_by_horizon: Optional[Dict[int, RidgeModelState]] = None,
        onnx_member: Optional[OnnxNowcastMember] = None,
        climatology_mean_dst: float = -15.0,
        input_quality: str = "VALID",
        reference_time: Optional[datetime] = None,
    ) -> List[Dict[str, Any]]:
        results: List[Dict[str, Any]] = []
        for spec in self.candidates:
            hw = (conformal_by_model or {}).get(spec.model_id)
            issuance, fallback_mode = issue_candidate_forecast(
                config=self.config,
                spec=spec,
                solar_wind=solar_wind,
                dst=dst,
                kp=kp,
                l1_selection=l1_selection,
                conformal_half_widths=hw,
                pretrained_ridge_by_horizon=pretrained_ridge_by_horizon,
                onnx_member=onnx_member,
                climatology_mean_dst=climatology_mean_dst,
                input_quality=input_quality,
                reference_time=reference_time,
            )
            results.append({
                "model_id": spec.model_id,
                "model_version": spec.model_version,
                "stage": spec.stage.value,
                "fallback_mode": fallback_mode,
                "issuance": issuance,
            })
        return results
