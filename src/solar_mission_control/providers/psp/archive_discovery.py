"""Independent newest-archive-date discovery per PSP product (bounded probes)."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Callable, Optional

from solar_mission_control.core.clock import ensure_utc


def discover_newest_archive_date(
    probe_fn: Callable[[datetime], bool],
    reference_time: datetime,
    fallback_lag_days: int = 60,
    max_lookback_days: int = 365,
) -> Optional[datetime]:
    """Find newest available public archive date using bounded expanding + binary probes."""
    ref = ensure_utc(reference_time).replace(hour=0, minute=0, second=0, microsecond=0)
    lag = 1
    found_lag: Optional[int] = None
    prev_missing_lag = 0

    while lag <= max_lookback_days:
        candidate = ref - timedelta(days=lag)
        try:
            if probe_fn(candidate):
                found_lag = lag
                break
        except TimeoutError:
            # Never treat CDF processing timeout as archive absence
            return candidate
        prev_missing_lag = lag
        lag = min(max_lookback_days + 1, lag * 2)

    if found_lag is None:
        return ref - timedelta(days=fallback_lag_days)

    lo = prev_missing_lag + 1
    hi = found_lag
    best = found_lag
    while lo <= hi:
        mid = (lo + hi) // 2
        candidate = ref - timedelta(days=mid)
        try:
            ok = probe_fn(candidate)
        except TimeoutError:
            return candidate
        if ok:
            best = mid
            hi = mid - 1
        else:
            lo = mid + 1
    return ref - timedelta(days=best)
