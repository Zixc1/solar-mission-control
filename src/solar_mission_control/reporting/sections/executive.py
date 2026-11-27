"""Executive summary section builder."""

from __future__ import annotations

from typing import Any, Dict

from solar_mission_control.reporting.formatting import format_number


def build_executive_section(snapshot_data: Dict[str, Any]) -> Dict[str, Any]:
    risk = snapshot_data.get("risk") or {}
    quality = snapshot_data.get("data_quality") or {}
    score = risk.get("score")
    level = risk.get("level") or "UNAVAILABLE"
    available = bool(risk.get("available"))
    score_display = f"{format_number(score, '.0f')}/100" if available and score is not None else "N/A — assessment incomplete"
    return {
        "available": available,
        "assessment_status": risk.get("assessment_status", "UNAVAILABLE"),
        "level": level,
        "score_display": score_display,
        "dominant_factor": risk.get("dominant_factor") or "N/A",
        "quality_status": quality.get("overall_status", "UNAVAILABLE"),
        "concerns": list(risk.get("concerns") or []),
    }
