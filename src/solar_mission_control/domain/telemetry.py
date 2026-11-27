"""Telemetry observation records and provenance-bearing Measurement contracts."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, Optional, Tuple


@dataclass(frozen=True)
class XRayData:
    timestamp: datetime
    flux_short: float  # NaN when channel missing — NEVER coerced to 0.0
    flux_long: float   # NaN when channel missing — NEVER coerced to 0.0
    satellite: str = "GOES"
    retrieved_at: Optional[str] = None
    provider_issued_at: Optional[str] = None
    payload_hash: Optional[str] = None


@dataclass(frozen=True)
class ProtonData:
    timestamp: datetime
    flux_10mev: float  # NaN when channel missing — NEVER coerced to 0.0
    flux_50mev: float
    flux_100mev: float
    satellite: str = "GOES"
    retrieved_at: Optional[str] = None
    provider_issued_at: Optional[str] = None
    payload_hash: Optional[str] = None


@dataclass(frozen=True)
class SolarWindData:
    timestamp: datetime
    speed: float       # km/s (NaN when missing)
    density: float     # cm^-3 (NaN when missing)
    temperature: float # K (NaN when missing)
    bz: float          # nT GSM (NaN when missing)
    bt: float          # nT GSM (NaN when missing)
    by: float = float("nan")
    source: str = "UNKNOWN"
    active: bool = False
    retrieved_at: Optional[str] = None
    provider_issued_at: Optional[str] = None
    payload_hash: Optional[str] = None
    bx: float = float("nan")


@dataclass(frozen=True)
class KpObservation:
    timestamp: datetime
    kp: float
    observation_class: str = "observed"  # observed | estimated | predicted
    source: str = "NOAA_SWPC"
    retrieved_at: Optional[str] = None
    first_seen_at: Optional[str] = None
    provider_issued_at: Optional[str] = None
    availability_status: str = "KNOWN"
    payload_hash: Optional[str] = None


@dataclass(frozen=True)
class DstObservation:
    timestamp: datetime
    dst: float
    source: str = "KYOTO_SWPC"
    retrieved_at: Optional[str] = None
    first_seen_at: Optional[str] = None
    provider_issued_at: Optional[str] = None
    availability_status: str = "KNOWN"
    payload_hash: Optional[str] = None


@dataclass(frozen=True)
class Measurement:
    """Displayed measurement carrying full provenance, units, coordinate frame, and quality."""

    name: str
    value: Optional[float]
    units: str
    source: str
    product: str
    observation_time: Optional[str]
    retrieved_at: Optional[str]
    provider_issued_at: Optional[str] = None
    first_seen_at: Optional[str] = None
    coordinate_frame: Optional[str] = None
    quality_status: str = "UNAVAILABLE"
    quality_flags: Tuple[str, ...] = ()
    age_seconds: Optional[float] = None
    payload_hash: Optional[str] = None
    raw_value: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "value": self.value,
            "units": self.units,
            "source": self.source,
            "product": self.product,
            "observation_time": self.observation_time,
            "retrieved_at": self.retrieved_at,
            "provider_issued_at": self.provider_issued_at,
            "first_seen_at": self.first_seen_at,
            "coordinate_frame": self.coordinate_frame,
            "quality_status": self.quality_status,
            "quality_flags": list(self.quality_flags),
            "age_seconds": self.age_seconds,
            "payload_hash": self.payload_hash,
            "raw_value": self.raw_value,
        }


@dataclass(frozen=True)
class WriteResult:
    """Explicit database write accounting (including WriteResult(0, 0) on empty input)."""

    changed: int
    attempted: int

    def to_dict(self) -> Dict[str, int]:
        return {"changed": self.changed, "attempted": self.attempted}
