"""Incident evaluation rules separating scientific severity from data-quality severity."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from solar_mission_control.config.models import AlertingConfig
from solar_mission_control.domain.enums import IncidentKind
from solar_mission_control.domain.snapshots import ReportSnapshot, unfreeze_value

_LEVEL_ORDER = {
    "NOMINAL": 0,
    "ELEVATED": 1,
    "MODERATE": 2,
    "HIGH": 3,
    "SEVERE": 4,
}


@dataclass(frozen=True)
class CandidateIncidentSignal:
    fingerprint: str
    kind: IncidentKind
    title: str
    scientific_severity: Optional[str]
    data_quality_severity: str
    selected_source: Optional[str]
    measurement_quality: str
    assessment_status: str
    summary: str
    details: Dict[str, Any]


def evaluate_snapshot_signals(
    snapshot: ReportSnapshot | Dict[str, Any],
    alert_cfg: AlertingConfig,
) -> List[CandidateIncidentSignal]:
    """Derive active alert signals separating scientific storm severity and feed health."""
    snap = snapshot.to_dict() if isinstance(snapshot, ReportSnapshot) else unfreeze_value(snapshot)
    risk = snap.get("risk") or {}
    quality = snap.get("data_quality") or {}
    conds = snap.get("conditions") or {}
    meas = conds.get("measurements") or {}
    l1_policy = risk.get("l1_source_policy") or {}

    selected_src = l1_policy.get("observation_source") or l1_policy.get("nowcast_source")
    overall_quality = str(quality.get("overall_status") or "UNAVAILABLE")
    assessment_status = str(risk.get("assessment_status") or "UNAVAILABLE")
    available = bool(risk.get("available"))
    level = str(risk.get("level") or "UNAVAILABLE")
    score = risk.get("score")
    missing_req = list(risk.get("missing_components") or [])

    signals: List[CandidateIncidentSignal] = []

    # 1. Distinct "assessment_unavailable" incident type when required feeds fail/stale
    if not available or score is None:
        signals.append(
            CandidateIncidentSignal(
                fingerprint="smc:assessment_unavailable",
                kind=IncidentKind.ASSESSMENT_UNAVAILABLE,
                title="Space Weather Risk Assessment Unavailable",
                scientific_severity=None,
                data_quality_severity="UNAVAILABLE" if assessment_status == "UNAVAILABLE" else "DEGRADED",
                selected_source=selected_src,
                measurement_quality=overall_quality,
                assessment_status=assessment_status,
                summary=f"Assessment incomplete/unavailable; missing or stale required inputs: {', '.join(missing_req) or 'all'}",
                details={"missing_components": missing_req, "risk_available": False},
            )
        )
    else:
        min_ord = _LEVEL_ORDER.get(alert_cfg.min_risk_level.upper(), 1)
        cur_ord = _LEVEL_ORDER.get(level.upper(), 0)
        if cur_ord >= min_ord:
            bz_val = (meas.get("imf_bz") or {}).get("value")
            sp_val = (meas.get("solar_wind_speed") or {}).get("value")
            kp_val = (meas.get("kp") or {}).get("value")
            signals.append(
                CandidateIncidentSignal(
                    fingerprint=f"smc:space_weather:{level}",
                    kind=IncidentKind.SPACE_WEATHER,
                    title=f"Space Weather Risk {level}",
                    scientific_severity=level,
                    data_quality_severity=overall_quality,
                    selected_source=selected_src,
                    measurement_quality=overall_quality,
                    assessment_status=assessment_status,
                    summary=f"Risk {level} ({score}/100); Kp={kp_val}, Speed={sp_val} km/s, Bz={bz_val} nT",
                    details={"score": score, "level": level, "dominant_factor": risk.get("dominant_factor")},
                )
            )

    # 2. Separate data-quality degradation incident (e.g., DONKI outage) when assessment itself may still run
    donki_status = str(quality.get("donki_status") or "UNAVAILABLE")
    if available and overall_quality != "VALID":
        signals.append(
            CandidateIncidentSignal(
                fingerprint="smc:data_quality:degraded",
                kind=IncidentKind.DATA_QUALITY,
                title="Upstream Feed Degraded",
                scientific_severity=level,
                data_quality_severity=overall_quality,
                selected_source=selected_src,
                measurement_quality=overall_quality,
                assessment_status=assessment_status,
                summary=f"Data quality {overall_quality} (DONKI: {donki_status})",
                details={"donki_status": donki_status, "warnings": list(quality.get("warnings") or [])},
            )
        )

    return signals
