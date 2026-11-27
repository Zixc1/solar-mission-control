"""Advisory operational skill monitor tracking verified skill vs persistence."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Dict, Optional


@dataclass(frozen=True)
class SkillMonitorStatus:
    status: str  # HEALTHY | ADVISORY_DEGRADED | INSUFFICIENT_DATA
    skill_vs_persistence: Optional[float]
    matched_samples: int
    advisory_note: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def evaluate_operational_skill(
    skill_vs_persistence: Optional[float],
    matched_samples: int,
    *,
    min_samples: int = 20,
    min_skill: float = 0.0,
) -> SkillMonitorStatus:
    """Advise operators without automatically mutating model weights on short recent windows."""
    if matched_samples < min_samples or skill_vs_persistence is None:
        return SkillMonitorStatus(
            status="INSUFFICIENT_DATA",
            skill_vs_persistence=skill_vs_persistence,
            matched_samples=matched_samples,
            advisory_note=f"Need >= {min_samples} verified samples (have {matched_samples})",
        )
    if skill_vs_persistence < min_skill:
        return SkillMonitorStatus(
            status="ADVISORY_DEGRADED",
            skill_vs_persistence=skill_vs_persistence,
            matched_samples=matched_samples,
            advisory_note=f"Skill ({skill_vs_persistence:.3f}) below persistence baseline; manual review recommended",
        )
    return SkillMonitorStatus(
        status="HEALTHY",
        skill_vs_persistence=skill_vs_persistence,
        matched_samples=matched_samples,
        advisory_note=f"Skill ({skill_vs_persistence:.3f}) exceeds persistence over {matched_samples} verified samples",
    )
