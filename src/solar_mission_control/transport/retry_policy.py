"""Retry and exponential backoff policy for transient HTTP/network failures."""

from __future__ import annotations

from dataclasses import dataclass
from typing import FrozenSet


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int = 3
    base_delay_seconds: float = 0.5
    max_delay_seconds: float = 10.0
    backoff_factor: float = 2.0
    retryable_statuses: FrozenSet[int] = frozenset({429, 500, 502, 503, 504})

    def should_retry_status(self, status_code: int, attempt: int) -> bool:
        return attempt < self.max_attempts and status_code in self.retryable_statuses

    def delay_for_attempt(self, attempt: int, retry_after_header: str | None = None) -> float:
        if retry_after_header:
            try:
                val = float(retry_after_header.strip())
                if val >= 0:
                    return min(val, self.max_delay_seconds)
            except ValueError:
                pass
        delay = self.base_delay_seconds * (self.backoff_factor ** max(0, attempt - 1))
        return min(delay, self.max_delay_seconds)
