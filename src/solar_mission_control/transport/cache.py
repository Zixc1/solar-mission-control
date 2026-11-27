"""Clock-aware TTL response cache consulted BEFORE provider cooldown checks."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Dict, Optional

from solar_mission_control.core.clock import utcnow
from solar_mission_control.transport.fetch_result import FetchResult


@dataclass
class _CacheEntry:
    result: FetchResult
    expires_at: datetime


class ResponseCache:
    """In-memory TTL cache keyed by canonical URL with hit/miss accounting."""

    def __init__(self, default_ttl_seconds: int = 180) -> None:
        self._default_ttl = max(1, int(default_ttl_seconds))
        self._entries: Dict[str, _CacheEntry] = {}
        self.hits: int = 0
        self.misses: int = 0

    def get(self, key: str) -> Optional[FetchResult]:
        entry = self._entries.get(key)
        if entry is None:
            self.misses += 1
            return None
        if utcnow() > entry.expires_at:
            self._entries.pop(key, None)
            self.misses += 1
            return None
        self.hits += 1
        return entry.result

    def set(self, key: str, result: FetchResult, ttl_seconds: Optional[int] = None) -> None:
        ttl = self._default_ttl if ttl_seconds is None else max(1, int(ttl_seconds))
        self._entries[key] = _CacheEntry(result=result, expires_at=utcnow() + timedelta(seconds=ttl))

    def clear(self) -> None:
        self._entries.clear()

    @property
    def hit_rate(self) -> Optional[float]:
        total = self.hits + self.misses
        if total == 0:
            return None
        return self.hits / total
