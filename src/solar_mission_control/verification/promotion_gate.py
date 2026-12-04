"""Multi-criterion verification release gate governing Experimental -> Shadow -> Candidate -> Operational."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class PromotionCriteria:
    min_eval_samples: int = 30
    min_skill_vs_persistence: float = 0.05
    min_storm_samples: int = 5
    min_storm_skill_vs_persistence: Optional[float] = None
    min_interval_coverage: float = 0.80
    max_interval_width_nt: float = 60.0
    max_false_alarm_ratio: Optional[float] = None
    require_positive_bootstrap_ci_lower: bool = False
    require_untouched_eval_period: bool = True
    require_availability_aware: bool = True
    require_source_switch_checked: bool = True


@dataclass(frozen=True)
class PromotionGateResult:
    passed: bool
    checks: Dict[str, bool] = field(default_factory=dict)
    failures: List[str] = field(default_factory=list)
    summary: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def evaluate_promotion_gate(
    evidence: Dict[str, Any],
    criteria: Optional[PromotionCriteria] = None,
) -> PromotionGateResult:
    """Verify all mandatory evidence criteria before promoting a candidate model to OPERATIONAL."""
    crit = criteria or PromotionCriteria()
    checks: Dict[str, bool] = {}
    failures: List[str] = []

    n = int(evidence.get("eval_samples") or 0)
    checks["min_eval_samples"] = n >= crit.min_eval_samples
    if not checks["min_eval_samples"]:
        failures.append(f"eval_samples={n} < {crit.min_eval_samples}")

    skill = evidence.get("skill_vs_persistence")
    checks["skill_vs_persistence"] = skill is not None and float(skill) >= crit.min_skill_vs_persistence
    if not checks["skill_vs_persistence"]:
        failures.append(f"skill_vs_persistence={skill} < {crit.min_skill_vs_persistence}")

    storm_n = int(evidence.get("storm_samples") or 0)
    checks["storm_breakdown"] = storm_n >= crit.min_storm_samples
    if not checks["storm_breakdown"]:
        failures.append(f"storm_samples={storm_n} < {crit.min_storm_samples}")

    if crit.min_storm_skill_vs_persistence is not None:
        storm_skill = evidence.get("storm_skill_vs_persistence")
        checks["storm_skill_vs_persistence"] = (
            storm_skill is not None and float(storm_skill) >= crit.min_storm_skill_vs_persistence
        )
        if not checks["storm_skill_vs_persistence"]:
            failures.append(
                f"storm_skill_vs_persistence={storm_skill} < {crit.min_storm_skill_vs_persistence}"
            )

    if crit.require_positive_bootstrap_ci_lower:
        ci_lo = evidence.get("bootstrap_skill_ci_low")
        checks["bootstrap_ci_lower_positive"] = ci_lo is not None and float(ci_lo) > 0.0
        if not checks["bootstrap_ci_lower_positive"]:
            failures.append(f"bootstrap_skill_ci_low={ci_lo} <= 0.0")

    if crit.max_false_alarm_ratio is not None:
        far = evidence.get("false_alarm_ratio")
        checks["false_alarm_ratio"] = far is not None and float(far) <= crit.max_false_alarm_ratio
        if not checks["false_alarm_ratio"]:
            failures.append(f"false_alarm_ratio={far} > {crit.max_false_alarm_ratio}")

    cov = evidence.get("empirical_coverage")
    width = evidence.get("mean_interval_width_nt")
    checks["interval_coverage"] = cov is not None and float(cov) >= crit.min_interval_coverage
    if not checks["interval_coverage"]:
        failures.append(f"empirical_coverage={cov} < {crit.min_interval_coverage}")
    checks["interval_width"] = width is not None and float(width) <= crit.max_interval_width_nt
    if not checks["interval_width"]:
        failures.append(f"mean_interval_width_nt={width} > {crit.max_interval_width_nt}")

    checks["availability_aware"] = (not crit.require_availability_aware) or bool(evidence.get("availability_aware"))
    if not checks["availability_aware"]:
        failures.append("availability_aware chronological verification missing")

    checks["untouched_eval_period"] = (not crit.require_untouched_eval_period) or bool(evidence.get("untouched_eval_period"))
    if not checks["untouched_eval_period"]:
        failures.append("untouched holdout evaluation period not confirmed")

    checks["source_switch_checked"] = (not crit.require_source_switch_checked) or bool(evidence.get("source_switch_checked"))
    if not checks["source_switch_checked"]:
        failures.append("missing-data / L1 source-switch evaluation missing")

    passed = all(checks.values())
    return PromotionGateResult(
        passed=passed,
        checks=checks,
        failures=failures,
        summary="PROMOTION GATE PASSED" if passed else f"PROMOTION GATE FAILED ({len(failures)} issues)",
    )


def apply_release_gate_disposition(
    registry: Any,
    model_id: str,
    model_version: str,
    gate_result: PromotionGateResult,
    evidence: Dict[str, Any],
) -> Any:
    """Promote passing candidates toward OPERATIONAL, or strictly retain failing candidates as EXPERIMENTAL."""
    from solar_mission_control.domain.enums import ModelLifecycleStage

    rec = registry.get(model_id, model_version)
    if rec is None:
        raise KeyError(f"Unknown model {model_id}:{model_version}")
    enriched = dict(evidence)
    enriched["gate_passed"] = gate_result.passed
    enriched["gate_checks"] = dict(gate_result.checks)
    enriched["gate_failures"] = list(gate_result.failures)
    enriched["gate_summary"] = gate_result.summary

    if gate_result.passed:
        if rec.stage == ModelLifecycleStage.SHADOW:
            registry.promote(model_id, model_version, ModelLifecycleStage.CANDIDATE, gate_passed=True, evidence=enriched)
        if registry.get(model_id, model_version).stage == ModelLifecycleStage.CANDIDATE:
            return registry.promote(model_id, model_version, ModelLifecycleStage.OPERATIONAL, gate_passed=True, evidence=enriched)
        return registry.promote(model_id, model_version, ModelLifecycleStage.OPERATIONAL, gate_passed=True, evidence=enriched)

    return registry.retain_as_experimental(model_id, model_version, evidence=enriched)
