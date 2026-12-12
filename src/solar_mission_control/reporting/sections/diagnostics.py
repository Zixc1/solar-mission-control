"""Experimental diagnostics and optional science-context section builder."""

from __future__ import annotations

from typing import Any, Dict


def build_diagnostics_section(snapshot_data: Dict[str, Any]) -> Dict[str, Any]:
    diag = snapshot_data.get("diagnostics") or {}
    nowcast = snapshot_data.get("nowcast") or {}
    sci = snapshot_data.get("science_context") or {}
    return {
        "magnetopause": diag.get("magnetopause") or {"available": False},
        "shock": diag.get("shock") or {"detected": False},
        "auroral": diag.get("auroral") or {"available": False},
        "coupling": diag.get("coupling") or {"available": False},
        "physics_nowcast": diag.get("physics_nowcast") or {"available": False},
        "huxt_solar_wind": diag.get("huxt_solar_wind") or {"available": False},
        "solar_mach": diag.get("solar_mach") or {"available": False},
        "geo_electrons": diag.get("geo_electrons") or {"available": False},
        "operational_read": diag.get("operational_read") or {},
        "quiet_context": diag.get("quiet_context") or {},
        "forecast_audit": diag.get("forecast_audit") or {"available": False},
        "active_region_disc": list(diag.get("active_region_disc") or []),
        "storm_analog": diag.get("storm_analog"),
        "storm_analogs": list(diag.get("storm_analogs") or []),
        "stereo_geometry": diag.get("stereo_geometry") or {},
        "cme_arrivals": list(diag.get("cme_arrivals") or []),
        "risk_trend_24h": diag.get("risk_trend_24h") or {},
        "threats": list(diag.get("threats") or []),
        "conditions_extra": diag.get("conditions_extra") or {},
        "unavailable_plates": list(diag.get("unavailable_plates") or []),
        "chart_series": diag.get("chart_series"),
        "input_sensitivity": nowcast.get("input_sensitivity"),
        "science_context": sci,
    }
