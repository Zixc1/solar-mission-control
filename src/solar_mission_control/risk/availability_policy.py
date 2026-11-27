"""Outage-safe component availability policy separating required vs context-only inputs."""

from __future__ import annotations

from typing import Dict, List, Sequence, Tuple

from solar_mission_control.domain.assessments import ComponentAssessment
from solar_mission_control.domain.enums import AssessmentStatus, QualityStatus
from solar_mission_control.domain.telemetry import Measurement


def evaluate_component_availability(
    measurements: Dict[str, Measurement],
    required_components: Sequence[str],
    context_only_components: Sequence[str],
) -> Tuple[AssessmentStatus, Tuple[str, ...], Dict[str, str]]:
    """Determine overall assessment eligibility without ever masking missing inputs as quiet."""
    comp_map = {
        "xray": ("xray_flux",),
        "protons": ("proton_flux_10mev",),
        "solar_wind": ("solar_wind_speed", "imf_bz"),
        "kp": ("kp",),
        "dst": ("dst",),
    }
    statuses: Dict[str, str] = {}
    missing_req: List[str] = []

    for comp in list(required_components) + list(context_only_components):
        keys = comp_map.get(comp, (comp,))
        m_list = [measurements.get(k) for k in keys]
        if not m_list or any(m is None or m.quality_status == QualityStatus.UNAVAILABLE.value for m in m_list):
            st = QualityStatus.UNAVAILABLE.value
        elif any(m is not None and m.quality_status == QualityStatus.INVALID.value for m in m_list):
            st = QualityStatus.INVALID.value
        elif any(m is not None and m.quality_status == QualityStatus.STALE.value for m in m_list):
            st = QualityStatus.STALE.value
        else:
            st = "AVAILABLE"
        statuses[comp] = st
        if comp in required_components and st != "AVAILABLE":
            missing_req.append(comp)

    if not missing_req:
        return AssessmentStatus.AVAILABLE, (), statuses
    if len(missing_req) == len(required_components):
        return AssessmentStatus.UNAVAILABLE, tuple(missing_req), statuses
    return AssessmentStatus.PARTIAL, tuple(missing_req), statuses


def component_scores_complete(assessments: Dict[str, ComponentAssessment]) -> bool:
    return all((not ca.required) or (ca.status == "AVAILABLE" and ca.score is not None) for ca in assessments.values())
