"""Product-layer validation result separating transport success from valid product parsing."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Generic, List, Optional, TypeVar

from solar_mission_control.domain.enums import ProductStatus, TransportStatus
from solar_mission_control.transport.fetch_result import FetchResult

T = TypeVar("T")


@dataclass(frozen=True)
class ProductResult(Generic[T]):
    """Outcome of parsing and validating one provider product."""

    provider: str
    product: str
    transport_status: TransportStatus
    product_status: ProductStatus
    records: T
    retrieved_at: Optional[str] = None
    provider_issued_at: Optional[str] = None
    payload_hash: Optional[str] = None
    valid_count: int = 0
    invalid_count: int = 0
    error: Optional[str] = None
    warnings: List[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.product_status in {ProductStatus.VALID, ProductStatus.DEGRADED}

    @classmethod
    def from_transport_failure(cls, provider: str, product: str, fetch: FetchResult, empty: T) -> "ProductResult[T]":
        p_status = (
            ProductStatus.SKIPPED
            if fetch.status == TransportStatus.COOLDOWN_SKIPPED
            else ProductStatus.UNAVAILABLE
        )
        return cls(
            provider=provider,
            product=product,
            transport_status=fetch.status,
            product_status=p_status,
            records=empty,
            retrieved_at=fetch.retrieved_at,
            provider_issued_at=fetch.provider_issued_at,
            payload_hash=fetch.payload_hash,
            error=fetch.error,
        )

    def metadata_dict(self) -> Dict[str, Any]:
        return {
            "provider": self.provider,
            "product": self.product,
            "transport_status": self.transport_status.value,
            "product_status": self.product_status.value,
            "retrieved_at": self.retrieved_at,
            "provider_issued_at": self.provider_issued_at,
            "payload_hash": self.payload_hash,
            "valid_count": self.valid_count,
            "invalid_count": self.invalid_count,
            "error": self.error,
            "warnings": list(self.warnings),
        }
