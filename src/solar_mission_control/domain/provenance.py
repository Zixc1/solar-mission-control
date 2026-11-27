"""Provenance contracts ensuring every displayed value and forecast is traceable."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, Optional, Tuple


def payload_sha256(payload: Any) -> str:
    """Compute a deterministic SHA-256 digest of bytes, text, or JSON-serializable objects."""
    if isinstance(payload, bytes):
        data = payload
    elif isinstance(payload, str):
        data = payload.encode("utf-8")
    else:
        data = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha256(data).hexdigest()


@dataclass(frozen=True)
class ObservationProvenance:
    """Full provenance record attached to every observation/measurement.

    Design rule: ``provider_issued_at`` MUST remain ``None`` whenever the upstream
    provider does not explicitly supply an issuance or Last-Modified timestamp.
    """

    observation_time: Optional[str]
    provider_issued_at: Optional[str]
    retrieved_at: Optional[str]
    first_seen_at: Optional[str]
    source: str
    product: str
    quality_status: str
    quality_flags: Tuple[str, ...] = ()
    coordinate_frame: Optional[str] = None
    units: Dict[str, str] = field(default_factory=dict)
    payload_hash: Optional[str] = None
    availability_status: str = "KNOWN"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "observation_time": self.observation_time,
            "provider_issued_at": self.provider_issued_at,
            "retrieved_at": self.retrieved_at,
            "first_seen_at": self.first_seen_at,
            "source": self.source,
            "product": self.product,
            "quality_status": self.quality_status,
            "quality_flags": list(self.quality_flags),
            "coordinate_frame": self.coordinate_frame,
            "units": dict(self.units),
            "payload_hash": self.payload_hash,
            "availability_status": self.availability_status,
        }


@dataclass(frozen=True)
class DespikeEdit:
    """Audit record preserving raw vs. cleaned value whenever despiking modifies a sample."""

    source: str
    observation_time: str
    field_name: str
    raw_value: Optional[float]
    cleaned_value: Optional[float]
    method: str = "hampel_or_validity_filter"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ForecastProvenance:
    """Immutable provenance attached to every archived forecast issuance."""

    forecast_id: str
    model_id: str
    model_version: str
    configuration_hash: str
    input_snapshot_id: str
    issued_at: str
    target_start: str
    target_end: str
    target_semantics: str
    selected_l1_source: Optional[str] = None
    selection_reason: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
