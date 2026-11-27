"""Provider registry mapping provider names to adapters."""

from __future__ import annotations

from typing import Dict, Iterable, Optional

from solar_mission_control.providers.base import ProviderAdapter


class ProviderRegistry:
    """Registry of active operational and science-context provider adapters."""

    def __init__(self) -> None:
        self._providers: Dict[str, ProviderAdapter] = {}

    def register(self, adapter: ProviderAdapter) -> None:
        self._providers[adapter.name] = adapter

    def get(self, name: str) -> Optional[ProviderAdapter]:
        return self._providers.get(name)

    def names(self) -> Iterable[str]:
        return tuple(self._providers.keys())

    def all(self) -> Dict[str, ProviderAdapter]:
        return dict(self._providers)
