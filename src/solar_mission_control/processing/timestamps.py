"""UTC timestamp parsing and formatting utilities for NOAA SWPC, NASA DONKI, and HTTP headers."""

from __future__ import annotations

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Optional

from solar_mission_control.core.clock import ensure_utc

_FORMATS = (
    "%Y-%m-%dT%H:%M:%S.%fZ",
    "%Y-%m-%dT%H:%M:%SZ",
    "%Y-%m-%dT%H:%MZ",
    "%Y-%m-%d %H:%M:%S.%f",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%d",
)


def parse_utc_timestamp(raw: Any) -> Optional[datetime]:
    """Parse ISO-8601, SWPC space-separated, or DONKI UTC timestamps into aware UTC datetimes."""
    if raw is None:
        return None
    if isinstance(raw, datetime):
        return ensure_utc(raw)
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    if not text:
        return None
    # Try standard ISO first (handles offsets like +00:00 and trailing Z in Python 3.11+)
    try:
        iso_text = text[:-1] + "+00:00" if text.endswith(("Z", "z")) else text
        return ensure_utc(datetime.fromisoformat(iso_text))
    except ValueError:
        pass
    for fmt in _FORMATS:
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def parse_http_datetime(raw: Optional[str]) -> Optional[str]:
    """Parse an HTTP Last-Modified header into ISO-8601 UTC; return None if absent/invalid."""
    if not raw or not isinstance(raw, str):
        return None
    try:
        dt = parsedate_to_datetime(raw.strip())
        if dt is None:
            return None
        return ensure_utc(dt).isoformat()
    except (TypeError, ValueError, IndexError):
        return None


def timestamp_iso(dt: Optional[datetime]) -> Optional[str]:
    """Format an optional datetime to UTC ISO-8601 or return None."""
    if dt is None:
        return None
    return ensure_utc(dt).isoformat()
