"""Plain-text operational report rendered directly from a single ReportSnapshot."""

from __future__ import annotations

from typing import Any, Dict

from solar_mission_control.domain.snapshots import ReportSnapshot, unfreeze_value
from solar_mission_control.reporting.formatting import format_number
from solar_mission_control.reporting.sections import (
    build_conditions_section,
    build_events_section,
    build_executive_section,
    build_forecast_section,
    build_quality_section,
)


def render_text_report(snapshot: ReportSnapshot | Dict[str, Any]) -> str:
    """Render deterministic text report guaranteed consistent with JSON and HTML views."""
    snap_dict = snapshot.to_dict() if isinstance(snapshot, ReportSnapshot) else unfreeze_value(snapshot)
    exec_sec = build_executive_section(snap_dict)
    conds = build_conditions_section(snap_dict)
    fc = build_forecast_section(snap_dict)
    qual = build_quality_section(snap_dict)
    evs = build_events_section(snap_dict)

    lines = [
        "=" * 78,
        "SOLAR MISSION CONTROL 6.0 — OPERATIONAL SPACE WEATHER REPORT",
        "=" * 78,
        f"Run ID:            {snap_dict.get('run_id')}",
        f"Generated At:      {snap_dict.get('generated_at')}",
        f"Content Hash:      {str(snap_dict.get('content_hash', ''))[:16]}",
        f"Config Hash:       {qual['config_hash']}",
        "",
        f"Risk Assessment:   {exec_sec['level']} ({exec_sec['score_display']}) [{exec_sec['assessment_status']}]",
        f"Dominant Factor:   {exec_sec['dominant_factor']}",
        f"Data Quality:      {qual['overall_status']} (DONKI: {qual['donki_status']})",
        f"L1 Selected Source:{qual['l1_source']} ({qual['l1_reason']})",
        f"Missing/Issues:    {qual['missing_summary']}",
        "",
        "OBSERVED CONDITIONS (with provenance)",
        "-" * 78,
    ]
    for card in conds:
        lines.append(
            f"  {card['title']:32s}: {card['display_value']} {card['units']} "
            f"[{card['status_label']}] | src={card['source']} | obs={card['observation_time']} | ret={card['retrieved_at']}"
        )

    lines.extend([
        "",
        "FORECAST OUTLOOK & OPERATIONAL NOWCAST",
        "-" * 78,
        f"  Outlook:           {fc['outlook_level']} | Peak Kp: {fc['peak_kp_display']} | M-Flare: {fc['m_flare_prob_display']} | X-Flare: {fc['x_flare_prob_display']}",
        f"  Nowcast Issued:    {fc['nowcast_issued_at']} | L1: {fc['nowcast_selected_l1']} ({fc['nowcast_selection_reason']})",
    ])
    for horizon, pred in sorted((fc["nowcast_predictions"] or {}).items()):
        lines.append(
            f"    +{horizon}: Dst {format_number(pred.get('dst_nt'), '.1f')} nT, "
            f"Kp ~{format_number(pred.get('kp_estimate'), '.2f')} "
            f"[{pred.get('target_semantics')}]"
        )
    lines.extend([
        "",
        f"EVENTS: Flares={evs['flare_count']}, CMEs={evs['cme_count']}, Storms={evs['storm_count']}, Shocks={evs['shock_count']}, SEPs={evs['sep_count']}",
        "=" * 78,
    ])
    return "\n".join(lines) + "\n"
