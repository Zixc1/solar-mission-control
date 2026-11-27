"""Solar and geomagnetic events section builder."""

from __future__ import annotations

from typing import Any, Dict


def build_events_section(snapshot_data: Dict[str, Any]) -> Dict[str, Any]:
    events = snapshot_data.get("events") or {}
    return {
        "flare_count": len(events.get("flares") or []),
        "cme_count": len(events.get("cmes") or []),
        "storm_count": len(events.get("storms") or []),
        "shock_count": len(events.get("shocks") or []),
        "sep_count": len(events.get("seps") or []),
        "events": events,
    }
