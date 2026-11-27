"""Forecast outlook & archived nowcast section builder."""

from __future__ import annotations

from typing import Any, Dict

from solar_mission_control.reporting.formatting import format_number, format_percent


def build_forecast_section(snapshot_data: Dict[str, Any]) -> Dict[str, Any]:
    outlook = snapshot_data.get("forecast_outlook") or {}
    nowcast = snapshot_data.get("nowcast") or {}
    return {
        "outlook_available": bool(outlook.get("available")),
        "outlook_level": outlook.get("level") or "UNAVAILABLE",
        "peak_kp_display": format_number(outlook.get("peak_kp"), ".1f"),
        "m_flare_prob_display": format_percent(outlook.get("m_flare_prob")),
        "x_flare_prob_display": format_percent(outlook.get("x_flare_prob")),
        "proton_prob_display": format_percent(outlook.get("proton_prob")),
        "outlook_summary": outlook.get("summary") or "Forecast outlook unavailable",
        "nowcast_available": bool(nowcast.get("available")),
        "nowcast_issued_at": nowcast.get("issued_at") or "N/A",
        "nowcast_model_version": nowcast.get("model_version") or "N/A",
        "nowcast_selected_l1": nowcast.get("selected_l1_source") or "N/A",
        "nowcast_selection_reason": nowcast.get("selection_reason") or "N/A",
        "nowcast_predictions": nowcast.get("predictions") or {},
        "spread_interpretation": nowcast.get("ensemble_spread_interpretation", "member_disagreement_diagnostic_only"),
    }
