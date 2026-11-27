"""Data quality and L1 source-selection section builder."""

from __future__ import annotations

from typing import Any, Dict


def build_quality_section(snapshot_data: Dict[str, Any]) -> Dict[str, Any]:
    quality = snapshot_data.get("data_quality") or {}
    risk = snapshot_data.get("risk") or {}
    l1 = snapshot_data.get("l1_validation") or {}
    policy = risk.get("l1_source_policy") or {}

    missing = list(quality.get("missing_required") or [])
    stale = list(quality.get("stale_required") or [])
    invalid = list(quality.get("invalid_required") or [])
    issues = []
    if missing:
        issues.append(f"Missing: {', '.join(missing)}")
    if stale:
        issues.append(f"Stale: {', '.join(stale)}")
    if invalid:
        issues.append(f"Invalid: {', '.join(invalid)}")

    return {
        "overall_status": quality.get("overall_status", "UNAVAILABLE"),
        "required_ready": bool(quality.get("required_ready")),
        "donki_status": quality.get("donki_status", "UNAVAILABLE"),
        "l1_source": policy.get("nowcast_source") or l1.get("recommended_source") or l1.get("active_source") or "Unavailable",
        "l1_reason": policy.get("nowcast_selection_reason") or l1.get("selection_reason") or "N/A",
        "missing_summary": "; ".join(issues) if issues else "None",
        "despike_edits_count": int(quality.get("despike_edits_count") or 0),
        "config_hash": str(snapshot_data.get("configuration_hash") or "N/A")[:16],
    }
