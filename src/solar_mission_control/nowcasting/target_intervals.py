"""Explicit forecast target interval semantics (never conflate point estimates with 3h Kp intervals)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Tuple

from solar_mission_control.core.clock import ensure_utc
from solar_mission_control.domain.enums import TargetSemantics


@dataclass(frozen=True)
class TargetInterval:
    target_start: datetime
    target_end: datetime
    semantics: str


def dst_hourly_target(issued_at: datetime, horizon_hours: int) -> TargetInterval:
    t = ensure_utc(issued_at).replace(minute=0, second=0, microsecond=0, tzinfo=timezone.utc) + timedelta(hours=int(horizon_hours))
    return TargetInterval(
        target_start=t,
        target_end=t + timedelta(hours=1),
        semantics=TargetSemantics.DST_HOURLY_POINT.value,
    )


def kp_three_hour_bin(dt: datetime) -> Tuple[datetime, datetime]:
    """Align any UTC datetime to its canonical NOAA 3-hour planetary Kp interval [00,03,06,...)."""
    u = ensure_utc(dt)
    bin_hour = (u.hour // 3) * 3
    start = u.replace(hour=bin_hour, minute=0, second=0, microsecond=0, tzinfo=timezone.utc)
    return start, start + timedelta(hours=3)


def kp_future_complete_interval(issued_at: datetime, horizon_hours: int) -> TargetInterval:
    """Return the first complete 3-hour Kp interval starting at or after ``issued_at + horizon_hours``."""
    ref = ensure_utc(issued_at) + timedelta(hours=int(horizon_hours))
    start, end = kp_three_hour_bin(ref)
    if start < ensure_utc(issued_at):
        start = start + timedelta(hours=3)
        end = start + timedelta(hours=3)
    return TargetInterval(
        target_start=start,
        target_end=end,
        semantics=TargetSemantics.KP_THREE_HOUR_INTERVAL.value,
    )
