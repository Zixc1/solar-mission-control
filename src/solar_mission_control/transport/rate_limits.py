"""Per-provider cooldown tracking (e.g. NASA DONKI HTTP 429 cooldown window)."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Dict, Optional

from solar_mission_control.core.clock import utcnow


class ProviderRateLimiter:
    """Tracks active rate-limit cooldown windows per provider."""

    def __init__(self, default_cooldown_seconds: int = 300) -> None:
        self._default_cooldown = max(1, int(default_cooldown_seconds))
        self._cooldown_until: Dict[str, datetime] = {}

    def trigger_cooldown(self, provider: str, seconds: Optional[int] = None) -> datetime:
        dur = self._default_cooldown if seconds is None else max(1, int(seconds))
        until = utcnow() + timedelta(seconds=dur)
        self._cooldown_until[provider] = until
        return until

    def is_in_cooldown(self, provider: str) -> bool:
        until = self._cooldown_until.get(provider)
        if until is None:
            return False
        if utcnow() >= until:
            self._cooldown_until.pop(provider, None)
            return False
        return True

    def remaining_seconds(self, provider: str) -> float:
        until = self._cooldown_until.get(provider)
        if until is None:
            return 0.0
        rem = (until - utcnow()).total_seconds()
        if rem <= 0:
            self._cooldown_until.pop(provider, None)
            return 0.0
        return rem

    def clear(self, provider: Optional[str] = None) -> None:
        if provider is None:
            self._cooldown_until.clear()
        else:
            self._cooldown_until.pop(provider, None)
