"""Alert incident lifecycle, channel delivery, and dead-letter domain records."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class AlertIncident:
    """Persistent alert incident (`OPEN -> UPDATED -> ACKNOWLEDGED -> RESOLVED`)."""

    incident_id: str
    fingerprint: str
    kind: str  # space_weather | data_quality | assessment_unavailable | feed_recovery
    title: str
    status: str  # OPEN | UPDATED | ACKNOWLEDGED | RESOLVED | EXPIRED
    scientific_severity: Optional[str]  # NOMINAL..SEVERE or None when assessment unavailable
    data_quality_severity: str          # OK | DEGRADED | UNAVAILABLE
    opened_at: str
    updated_at: str
    resolved_at: Optional[str] = None
    acknowledged_at: Optional[str] = None
    acknowledged_by: Optional[str] = None
    expires_at: Optional[str] = None
    evidence_window_start: Optional[str] = None
    evidence_window_end: Optional[str] = None
    selected_source: Optional[str] = None
    measurement_quality: str = "UNAVAILABLE"
    assessment_status: str = "UNAVAILABLE"
    summary: str = ""
    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class DeliveryRecord:
    """Per-channel delivery state enabling independent retries and deduplication."""

    delivery_id: str
    incident_id: str
    channel: str
    dedupe_key: str
    status: str  # PENDING | SENT | FAILED | DEAD_LETTER | SKIPPED
    attempts: int
    last_attempt_at: Optional[str]
    target_redacted: str
    error: Optional[str] = None
    response_code: Optional[int] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class DeadLetterRecord:
    """Audited dead-letter alert entry supporting controlled operator replay."""

    dead_letter_id: str
    incident_id: str
    channel: str
    target_redacted: str
    payload_json: str
    failure_reason: str
    created_at: str
    replayed_at: Optional[str] = None
    replay_operator: Optional[str] = None
    replay_status: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
