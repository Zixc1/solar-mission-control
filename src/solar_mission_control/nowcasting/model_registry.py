"""Model lifecycle registry enforcing Experimental -> Shadow -> Candidate -> Operational stages."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from solar_mission_control.core.exceptions import VerificationGateError
from solar_mission_control.domain.enums import ModelLifecycleStage
from solar_mission_control.version import VERSION

ALLOWED_TRANSITIONS = {
    ModelLifecycleStage.EXPERIMENTAL: {ModelLifecycleStage.SHADOW, ModelLifecycleStage.RETIRED},
    ModelLifecycleStage.SHADOW: {ModelLifecycleStage.CANDIDATE, ModelLifecycleStage.EXPERIMENTAL, ModelLifecycleStage.RETIRED},
    ModelLifecycleStage.CANDIDATE: {
        ModelLifecycleStage.OPERATIONAL,
        ModelLifecycleStage.SHADOW,
        ModelLifecycleStage.EXPERIMENTAL,
        ModelLifecycleStage.RETIRED,
    },
    ModelLifecycleStage.OPERATIONAL: {ModelLifecycleStage.RETIRED},
    ModelLifecycleStage.RETIRED: set(),
}


@dataclass(frozen=True)
class ModelRecord:
    model_id: str
    model_version: str
    stage: ModelLifecycleStage
    family: str
    description: str
    artifact_path: Optional[str] = None
    verification_evidence: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["stage"] = self.stage.value
        return d


class ModelRegistry:
    """In-memory and JSON-backed registry of registered nowcast models."""

    def __init__(self) -> None:
        self._models: Dict[str, ModelRecord] = {}
        self.register(
            ModelRecord(
                model_id="smc_operational_ensemble",
                model_version=VERSION,
                stage=ModelLifecycleStage.OPERATIONAL,
                family="physical_ridge_persistence_ensemble",
                description="Burton/OBrien-McPherron + Causal Ridge + Issuance Persistence ensemble",
            )
        )

    def register(self, record: ModelRecord) -> None:
        key = f"{record.model_id}:{record.model_version}"
        self._models[key] = record

    def get(self, model_id: str, model_version: str) -> Optional[ModelRecord]:
        return self._models.get(f"{model_id}:{model_version}")

    def active_operational(self) -> ModelRecord:
        ops = [m for m in self._models.values() if m.stage == ModelLifecycleStage.OPERATIONAL]
        if not ops:
            raise VerificationGateError("No operational model registered")
        return sorted(ops, key=lambda m: (m.model_id, m.model_version))[-1]

    def promote(
        self,
        model_id: str,
        model_version: str,
        target_stage: ModelLifecycleStage,
        gate_passed: bool = False,
        evidence: Optional[Dict[str, Any]] = None,
    ) -> ModelRecord:
        rec = self.get(model_id, model_version)
        if rec is None:
            raise VerificationGateError(f"Unknown model {model_id}:{model_version}")
        if target_stage not in ALLOWED_TRANSITIONS[rec.stage]:
            raise VerificationGateError(
                f"Illegal model lifecycle transition {rec.stage.value} -> {target_stage.value}"
            )
        if target_stage == ModelLifecycleStage.OPERATIONAL and not gate_passed:
            raise VerificationGateError(
                "Promotion to OPERATIONAL requires passing the Verification PromotionGate"
            )
        updated = ModelRecord(
            model_id=rec.model_id,
            model_version=rec.model_version,
            stage=target_stage,
            family=rec.family,
            description=rec.description,
            artifact_path=rec.artifact_path,
            verification_evidence=dict(evidence or rec.verification_evidence),
        )
        self.register(updated)
        return updated

    def retain_as_experimental(
        self,
        model_id: str,
        model_version: str,
        evidence: Optional[Dict[str, Any]] = None,
    ) -> ModelRecord:
        """Retain or demote a candidate/shadow model as EXPERIMENTAL when a release gate fails."""
        rec = self.get(model_id, model_version)
        if rec is None:
            raise VerificationGateError(f"Unknown model {model_id}:{model_version}")
        if rec.stage == ModelLifecycleStage.EXPERIMENTAL:
            updated = ModelRecord(
                model_id=rec.model_id,
                model_version=rec.model_version,
                stage=ModelLifecycleStage.EXPERIMENTAL,
                family=rec.family,
                description=rec.description,
                artifact_path=rec.artifact_path,
                verification_evidence=dict(evidence or rec.verification_evidence),
            )
            self.register(updated)
            return updated
        return self.promote(
            model_id,
            model_version,
            ModelLifecycleStage.EXPERIMENTAL,
            gate_passed=False,
            evidence=evidence,
        )

    def list_models(self) -> List[ModelRecord]:
        return list(self._models.values())

    def save_json(self, path: str | Path) -> None:
        Path(path).write_text(
            json.dumps({"models": [m.to_dict() for m in self._models.values()]}, indent=2),
            encoding="utf-8",
        )
