"""Schema validation for NASA DONKI responses (catches HTTP 200 error objects)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple


def validate_donki_list(raw: Any, endpoint: str) -> Tuple[bool, List[Dict[str, Any]], Optional[str]]:
    """Verify DONKI payload is a JSON list of dict records, rejecting error dicts."""
    if raw is None:
        return True, [], None
    if isinstance(raw, dict):
        msg = raw.get("error", {})
        if isinstance(msg, dict):
            msg = msg.get("message") or msg.get("code") or str(msg)
        return False, [], f"{endpoint}: HTTP 200 returned error object instead of list ({msg})"
    if not isinstance(raw, list):
        return False, [], f"{endpoint}: Expected JSON list, got {type(raw).__name__}"
    rows = [item for item in raw if isinstance(item, dict)]
    return True, rows, None
