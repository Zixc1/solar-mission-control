"""Strict schema validation for NOAA SWPC payloads (rejects HTTP 200 error dicts)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from solar_mission_control.processing.normalization import normalise_swpc_product


def validate_swpc_list(raw: Any, required_any_keys: Tuple[str, ...] = ()) -> Tuple[bool, List[Dict[str, Any]], Optional[str]]:
    """Validate that a SWPC response is a JSON list of records, not an error object."""
    if not isinstance(raw, list):
        return False, [], f"Expected JSON list, got {type(raw).__name__}"
    rows = normalise_swpc_product(raw)
    if not rows:
        return True, [], None
    if required_any_keys:
        sample = rows[0]
        lowered = {str(k).lower() for k in sample.keys()}
        if not any(k.lower() in lowered for k in required_any_keys):
            return False, [], f"Missing expected columns {required_any_keys}; got {sorted(lowered)[:8]}"
    return True, rows, None
