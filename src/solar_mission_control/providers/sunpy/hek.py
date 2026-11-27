"""SunPy HEK (Heliophysics Event Knowledgebase) context adapter."""

from __future__ import annotations

from typing import Any, Dict, List


def query_hek_events(start_iso: str, end_iso: str, event_type: str = "FL") -> List[Dict[str, Any]]:
    """Query HEK events when SunPy net is available; returns empty list offline."""
    try:
        from sunpy.net import attrs as a, hek  # type: ignore[import-not-found]
        client = hek.HEKClient()
        res = client.search(a.Time(start_iso, end_iso), a.hek.EventType(event_type))
        return [dict(row) for row in res[:50]]
    except Exception:
        return []
