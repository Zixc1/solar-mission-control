"""Risk assessment and component availability domain models."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Tuple


@dataclass(frozen=True)
class ComponentAssessment:
    name: str
    required: bool
    status: str  # AVAILABLE | STALE | INVALID | UNAVAILABLE
    score: Optional[float]  # None when unavailable/stale/invalid — NEVER 0
    reason: str
    age_seconds: Optional[float] = None
    maximum_age_seconds: Optional[float] = None
    source: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class RiskAssessment:
    assessment_status: str  # AVAILABLE | PARTIAL | UNAVAILABLE
    available: bool
    score: Optional[float]  # None when required feeds unavailable/stale/invalid
    observations_only_score: Optional[float]
    forecast_component_score: Optional[float]
    forecast_available: bool
    level: str  # NOMINAL..SEVERE or UNAVAILABLE
    dominant_factor: Optional[str]
    missing_components: Tuple[str, ...] = ()
    component_assessments: Dict[str, ComponentAssessment] = field(default_factory=dict)
    component_score_available: Dict[str, bool] = field(default_factory=dict)
    l1_source_policy: Dict[str, Optional[str]] = field(default_factory=dict)
    concerns: List[str] = field(default_factory=list)
    explanations: List[str] = field(default_factory=list)

    @property
    def risk_contract(self) -> Dict[str, Any]:
        return {
            "available": self.available,
            "status": self.assessment_status,
            "score": self.score,
            "level": self.level,
            "missing_components": list(self.missing_components),
        }

    def to_dict(self) -> Dict[str, Any]:
        return {
            "assessment_status": self.assessment_status,
            "available": self.available,
            "score": self.score,
            "overall_risk": self.score,
            "observations_only_score": self.observations_only_score,
            "forecast_component_score": self.forecast_component_score,
            "forecast_available": self.forecast_available,
            "level": self.level,
            "dominant_factor": self.dominant_factor,
            "missing_components": list(self.missing_components),
            "component_assessments": {k: v.to_dict() for k, v in self.component_assessments.items()},
            "component_score_available": dict(self.component_score_available),
            "l1_source_policy": dict(self.l1_source_policy),
            "concerns": list(self.concerns),
            "explanations": list(self.explanations),
            "risk_contract": self.risk_contract,
        }
