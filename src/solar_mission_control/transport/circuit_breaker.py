"""Simple per-provider circuit breaker protecting cycles from prolonged outages."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Dict, Optional

from solar_mission_control.core.clock import utcnow


@dataclass
class _BreakerState:
    failures: int = 0
    opened_until: Optional[datetime] = None


class CircuitBreaker:
    """Trips after consecutive transport failures and half-opens after recovery window."""

    def __init__(self, failure_threshold: int = 5, reset_seconds: int = 120) -> None:
        self._threshold = max(1, int(failure_threshold))
        self._reset_seconds = max(1, int(reset_seconds))
        self._states: Dict[str, _BreakerState] = {}

    def is_open(self, key: str) -> bool:
        st = self._states.get(key)
        if st is None or st.opened_until is None:
            return False
        if utcnow() >= st.opened_until:
            st.opened_until = None
            st.failures = max(0, self._threshold - 1)
            return False
        return True

    def record_success(self, key: str) -> None:
        self._states.pop(key, None)

    def record_failure(self, key: str) -> None:
        st = self._states.setdefault(key, _BreakerState())
        st.failures += 1
        if st.failures >= self._threshold:
            st.opened_until = utcnow() + timedelta(seconds=self._reset_seconds)
