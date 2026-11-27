"""Observed conditions section builder preserving provenance and NaN-safe display."""

from __future__ import annotations

from typing import Any, Dict, List

from solar_mission_control.reporting.formatting import format_age, format_number, format_scientific

_LABELS = {
    "xray_flux": "GOES X-Ray Flux (0.1-0.8 nm)",
    "proton_flux_10mev": "GOES >=10 MeV Protons",
    "solar_wind_speed": "Solar Wind Speed (L1)",
    "solar_wind_density": "Solar Wind Density (L1)",
    "imf_bz": "IMF Bz (GSM)",
    "imf_bt": "IMF Total |B|",
    "kp": "Planetary Kp Index",
    "dst": "Kyoto Dst Index (Context-Only)",
}


def build_conditions_section(snapshot_data: Dict[str, Any]) -> List[Dict[str, Any]]:
    conds = snapshot_data.get("conditions") or {}
    meas = conds.get("measurements") or {}
    cards: List[Dict[str, Any]] = []
    for key, title in _LABELS.items():
        m = meas.get(key) or {}
        val = m.get("value")
        status = str(m.get("quality_status") or "UNAVAILABLE")
        if key == "xray_flux":
            disp = format_scientific(val)
        elif key == "kp":
            disp = format_number(val, ".1f")
        else:
            disp = format_number(val, ".2f" if key == "imf_bz" else ".1f")
        flags = m.get("quality_flags") or []
        cards.append({
            "key": key,
            "title": title,
            "display_value": disp,
            "units": m.get("units") or "",
            "source": m.get("source") or "N/A",
            "observation_time": m.get("observation_time") or "Unavailable",
            "retrieved_at": m.get("retrieved_at") or "Unavailable",
            "age": format_age(m.get("age_seconds")),
            "coordinate_frame": m.get("coordinate_frame") or "N/A",
            "quality_flags": ", ".join(flags) if flags else "None",
            "status_label": status,
            "status_class": status.lower(),
        })
    return cards
