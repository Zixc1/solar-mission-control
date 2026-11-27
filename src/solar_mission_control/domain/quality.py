"""Data quality, feed health, and eligibility summary domain models."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Tuple


@dataclass(frozen=True)
class FeedHealth:
    product: str
    provider: str
    transport_status: str
    product_status: str
    quality_status: str
    valid_count: int = 0
    invalid_count: int = 0
    age_seconds: Optional[float] = None
    max_age_seconds: Optional[float] = None
    retrieved_at: Optional[str] = None
    provider_issued_at: Optional[str] = None
    payload_hash: Optional[str] = None
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class DataQualityReport:
    overall_status: str
    required_ready: bool
    missing_required: Tuple[str, ...] = ()
    stale_required: Tuple[str, ...] = ()
    invalid_required: Tuple[str, ...] = ()
    donki_status: str = "UNAVAILABLE"
    donki_endpoints: Dict[str, str] = field(default_factory=dict)
    feeds: Dict[str, FeedHealth] = field(default_factory=dict)
    despike_edits_count: int = 0
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "overall_status": self.overall_status,
            "required_ready": self.required_ready,
            "missing_required": list(self.missing_required),
            "stale_required": list(self.stale_required),
            "invalid_required": list(self.invalid_required),
            "donki_status": self.donki_status,
            "donki_endpoints": dict(self.donki_endpoints),
            "feeds": {k: v.to_dict() for k, v in self.feeds.items()},
            "despike_edits_count": self.despike_edits_count,
            "warnings": list(self.warnings),
        }
