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
        "storm_analog": diag.get("storm_analog"),
        "input_sensitivity": nowcast.get("input_sensitivity"),
        "science_context": sci,
    }
