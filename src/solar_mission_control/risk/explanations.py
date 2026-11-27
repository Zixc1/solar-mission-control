"""Human-readable risk concerns and provenance explanations."""

from __future__ import annotations

from typing import Dict, List, Sequence

from solar_mission_control.domain.assessments import ComponentAssessment
from solar_mission_control.domain.forecasts import ForecastOutlook


def build_risk_explanations(
    component_assessments: Dict[str, ComponentAssessment],
    missing_required: Sequence[str],
    outlook: ForecastOutlook,
) -> tuple[List[str], List[str]]:
    concerns: List[str] = []
    explanations: List[str] = []

    if missing_required:
        concerns.append(
            f"Assessment incomplete: required inputs unavailable/stale/invalid ({', '.join(missing_required)})"
        )
    if not outlook.available:
        missing_str = ", ".join(outlook.missing_products) if outlook.missing_products else "forecast feeds"
        concerns.append(f"Forecast products unavailable ({missing_str}); score is observations-only")

    for name, ca in component_assessments.items():
        if ca.score is not None and ca.score >= 50.0:
            concerns.append(f"Elevated {name}: {ca.reason}")
        explanations.append(f"{name}: {ca.status} — {ca.reason}")
    return concerns, explanations
