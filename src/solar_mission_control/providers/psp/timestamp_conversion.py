"""PSP epoch/CDF timestamp conversion helpers."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, List, Optional

from solar_mission_control.processing.finite_numbers import is_finite_number
from solar_mission_control.processing.timestamps import parse_utc_timestamp


def convert_psp_timestamp(raw: Any) -> Optional[datetime]:
    """Convert Unix seconds, ISO strings, or numpy datetime64 into UTC datetime."""
    if raw is None:
        return None
    if isinstance(raw, datetime):
        return raw.astimezone(timezone.utc) if raw.tzinfo else raw.replace(tzinfo=timezone.utc)
    if is_finite_number(raw):
        val = float(raw)
        if val > 1e12:
            val /= 1e9  # nanoseconds
        elif val > 1e10:
            val /= 1e3  # milliseconds
        try:
            return datetime.fromtimestamp(val, tz=timezone.utc)
        except (OSError, OverflowError, ValueError):
            return None
    return parse_utc_timestamp(str(raw))


def convert_timestamp_series(raw_values: List[Any]) -> List[Optional[datetime]]:
    return [convert_psp_timestamp(v) for v in raw_values]
