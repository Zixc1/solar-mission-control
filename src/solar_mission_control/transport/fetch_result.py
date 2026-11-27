"""Structured transport result and acquisition batch contracts."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

from solar_mission_control.domain.enums import TransportStatus


@dataclass(frozen=True)
class FetchResult:
    """Transport-layer outcome strictly separated from product schema validation."""

    url: str
    status: TransportStatus
    http_status: Optional[int] = None
    data: Any = None
    raw_bytes: Optional[bytes] = None
    payload_hash: Optional[str] = None
    retrieved_at: Optional[str] = None
    provider_issued_at: Optional[str] = None
    content_type: Optional[str] = None
    from_cache: bool = False
    latency_ms: float = 0.0
    error: Optional[str] = None
    provider: str = ""
    product: str = ""

    @property
    def ok(self) -> bool:
        return self.status in {TransportStatus.OK, TransportStatus.CACHED}

    def metadata_dict(self) -> Dict[str, Any]:
        return {
            "url": self.url,
            "status": self.status.value,
            "http_status": self.http_status,
            "payload_hash": self.payload_hash,
            "retrieved_at": self.retrieved_at,
            "provider_issued_at": self.provider_issued_at,
            "content_type": self.content_type,
            "from_cache": self.from_cache,
            "latency_ms": round(self.latency_ms, 2),
            "error": self.error,
            "provider": self.provider,
            "product": self.product,
        }


@dataclass
class FetchCapture:
    """Per-scope transport result collector isolated via ContextVar."""

    results: List[FetchResult] = field(default_factory=list)

    def record(self, result: FetchResult) -> None:
        self.results.append(result)

    @property
    def errors(self) -> List[str]:
        return [r.error for r in self.results if not r.ok and r.error]

    @property
    def last(self) -> Optional[FetchResult]:
        return self.results[-1] if self.results else None


@dataclass
class AcquisitionBatch:
    """Single-pass prefetched result map preventing cache-TTL races across parsers."""

    results_by_url: Dict[str, FetchResult] = field(default_factory=dict)

    def put(self, url: str, result: FetchResult) -> None:
        self.results_by_url[url] = result

    def get(self, url: str) -> Optional[FetchResult]:
        return self.results_by_url.get(url)

    def __len__(self) -> int:
        return len(self.results_by_url)
