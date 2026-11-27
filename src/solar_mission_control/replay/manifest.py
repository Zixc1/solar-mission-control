"""Replay manifest contract separating deterministic content from execution metadata."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class ReplayExecutionMetadata:
    version: str
    source_db: str
    executed_at: str
    network_access: bool = False
    replay_run_id: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ReplayResult:
    """Replay output whose ``assessment_hash`` is strictly identical across repeated runs."""

    policy: str
    retrospective_analysis: bool
    simulated_at: str
    configuration_hash: str
    assessment_hash: str
    assessment: Dict[str, Any]
    limitations: List[str]
    execution: ReplayExecutionMetadata

    def to_dict(self) -> Dict[str, Any]:
        return {
            "policy": self.policy,
            "retrospective_analysis": self.retrospective_analysis,
            "simulated_at": self.simulated_at,
            "configuration_hash": self.configuration_hash,
            "assessment_hash": self.assessment_hash,
            "assessment": self.assessment,
            "limitations": list(self.limitations),
            "execution": self.execution.to_dict(),
        }
