"""Forecast issuance, horizon prediction, and model registry domain contracts."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class ForecastHorizonPrediction:
    horizon_hours: int
    target_start: str
    target_end: str
    target_semantics: str
    dst_nt: Optional[float]
    kp_estimate: Optional[float]
    kp_target_semantics: str
    ensemble_mean_minus_std_nt: Optional[float] = None
    ensemble_mean_plus_std_nt: Optional[float] = None
    ensemble_spread_nt: Optional[float] = None
    ensemble_spread_interpretation: str = "member_disagreement_diagnostic_only"
    conformal_lower_nt: Optional[float] = None
    conformal_upper_nt: Optional[float] = None
    conformal_alpha: Optional[float] = None
    member_predictions_nt: Dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ForecastIssuance:
    """Immutable forecast issuance record persisted before publication."""

    forecast_id: str
    available: bool
    model_id: str
    model_version: str
    model_stage: str
    configuration_hash: str
    input_snapshot_id: str
    issued_at: str
    target_start: str
    target_end: str
    target_semantics: str
    selected_l1_source: Optional[str]
    selection_reason: Optional[str]
    inputs: Dict[str, Optional[float]] = field(default_factory=dict)
    predictions: Dict[str, ForecastHorizonPrediction] = field(default_factory=dict)
    reason: Optional[str] = None
    ensemble_spread_interpretation: str = "member_disagreement_diagnostic_only"
    input_sensitivity: Optional[Dict[str, Any]] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "forecast_id": self.forecast_id,
            "available": self.available,
            "model_id": self.model_id,
            "model_version": self.model_version,
            "model_stage": self.model_stage,
            "configuration_hash": self.configuration_hash,
            "input_snapshot_id": self.input_snapshot_id,
            "issued_at": self.issued_at,
            "target_start": self.target_start,
            "target_end": self.target_end,
            "target_semantics": self.target_semantics,
            "selected_l1_source": self.selected_l1_source,
            "selection_reason": self.selection_reason,
            "inputs": dict(self.inputs),
            "predictions": {k: v.to_dict() for k, v in self.predictions.items()},
            "reason": self.reason,
            "ensemble_spread_interpretation": self.ensemble_spread_interpretation,
            "input_sensitivity": self.input_sensitivity,
        }


@dataclass(frozen=True)
class ExternalForecastPoint:
    provider: str
    product: str
    issued_at: str
    target_start: str
    target_end: str
    target_semantics: str
    value: Optional[float]
    retrieved_at: Optional[str] = None
    payload_hash: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ForecastOutlook:
    available: bool
    level: str  # UNAVAILABLE when missing — NEVER coerced to NOMINAL/0%
    peak_kp: Optional[float] = None
    m_flare_prob: Optional[float] = None
    x_flare_prob: Optional[float] = None
    proton_prob: Optional[float] = None
    missing_products: List[str] = field(default_factory=list)
    summary: str = "Forecast outlook unavailable"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
