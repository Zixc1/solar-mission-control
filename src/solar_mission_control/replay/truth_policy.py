"""Replay truth policy definitions distinguishing as-known-then vs final revised truth."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Dict

from solar_mission_control.domain.enums import ReplayPolicy


@dataclass(frozen=True)
class TruthPolicySpec:
    policy: ReplayPolicy
    retrospective_analysis: bool
    description: str

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["policy"] = self.policy.value
        return d


def resolve_truth_policy(policy: str | ReplayPolicy) -> TruthPolicySpec:
    p = policy if isinstance(policy, ReplayPolicy) else ReplayPolicy(str(policy).strip().lower())
    if p == ReplayPolicy.AS_KNOWN_THEN:
        return TruthPolicySpec(
            policy=p,
            retrospective_analysis=False,
            description="Only observation versions available to the application at or before the simulated clock time.",
        )
    return TruthPolicySpec(
        policy=ReplayPolicy.FINAL_REVISED_TRUTH,
        retrospective_analysis=True,
        description="Retrospective analysis allowing later upstream observation revisions for targets at or before simulated time.",
    )
