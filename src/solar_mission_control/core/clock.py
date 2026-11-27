"""Injectable UTC clock primitives for deterministic replay and testing."""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from typing import Callable, Iterator, Optional

ClockFn = Callable[[], datetime]

_CLOCK_VAR: ContextVar[Optional[ClockFn]] = ContextVar("smc_clock", default=None)


def ensure_utc(dt: datetime) -> datetime:
    """Return a timezone-aware UTC datetime."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def utcnow() -> datetime:
    """Return the active UTC timestamp (pinned during replay/tests, wall clock otherwise)."""
    fn = _CLOCK_VAR.get()
    if fn is not None:
        return ensure_utc(fn())
    return datetime.now(timezone.utc)


def utcnow_iso() -> str:
    """Return the active UTC timestamp formatted as ISO-8601."""
    return utcnow().isoformat()


def real_utcnow() -> datetime:
    """Return the unpinned wall-clock UTC timestamp (execution metadata only)."""
    return datetime.now(timezone.utc)


class Clock:
    """Injectable clock object delegating to fixed time or active context clock."""

    def __init__(self, fixed: Optional[datetime] = None) -> None:
        self._fixed = ensure_utc(fixed) if fixed is not None else None

    def now(self) -> datetime:
        if self._fixed is not None:
            return self._fixed
        return utcnow()

    def now_iso(self) -> str:
        return self.now().isoformat()

    @contextmanager
    def pin(self, at: datetime) -> Iterator[datetime]:
        with fixed_clock(at) as pinned:
            yield pinned


@contextmanager
def fixed_clock(at: datetime) -> Iterator[datetime]:
    """Pin ``utcnow()`` to ``at`` within the current task/thread context."""
    pinned = ensure_utc(at)
    token = _CLOCK_VAR.set(lambda: pinned)
    try:
        yield pinned
    finally:
        _CLOCK_VAR.reset(token)
