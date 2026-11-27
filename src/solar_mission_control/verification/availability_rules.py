"""Availability-time ordering rules preventing look-ahead leakage in verification."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from solar_mission_control.core.clock import ensure_utc


def is_eligible_strict_observation(
    *,
    availability_status: str,
    first_seen_at: Optional[datetime],
    reference_time: datetime,
    allow_legacy: bool = False,
) -> bool:
    """Reject UNKNOWN_LEGACY rows and future-seen observations during strict evaluation."""
    if availability_status != "KNOWN":
        return bool(allow_legacy)
    if first_seen_at is None:
        return False
    return ensure_utc(first_seen_at) <= ensure_utc(reference_time)


def is_causally_issued_before_target(issued_at: datetime, target_start: datetime) -> bool:
    """Confirm forecast was issued strictly before its verification target begins."""
    return ensure_utc(issued_at) < ensure_utc(target_start)
