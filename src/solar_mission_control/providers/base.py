"""Abstract provider adapter protocol."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict

from solar_mission_control.providers.product_result import ProductResult


class ProviderAdapter(ABC):
    """Base contract for upstream space weather data providers."""

    name: str = "base"

    @abstractmethod
    def fetch_products(self, **kwargs: Any) -> Dict[str, ProductResult[Any]]:
        """Acquire and validate products owned by this provider."""
