"""Enumerations for transport, product, observation, assessment, forecasting, and alerting."""

from __future__ import annotations

from enum import Enum


class TransportStatus(str, Enum):
    OK = "OK"
    CACHED = "CACHED"
    RATE_LIMITED = "RATE_LIMITED"
    COOLDOWN_SKIPPED = "COOLDOWN_SKIPPED"
    HTTP_ERROR = "HTTP_ERROR"
    NETWORK_ERROR = "NETWORK_ERROR"
    TIMEOUT = "TIMEOUT"
    CIRCUIT_OPEN = "CIRCUIT_OPEN"
    NETWORK_DISABLED = "NETWORK_DISABLED"


class ProductStatus(str, Enum):
    VALID = "VALID"
    EMPTY = "EMPTY"
    INVALID_SCHEMA = "INVALID_SCHEMA"
    DEGRADED = "DEGRADED"
    UNAVAILABLE = "UNAVAILABLE"
    SKIPPED = "SKIPPED"


class QualityStatus(str, Enum):
    VALID = "VALID"
    DEGRADED = "DEGRADED"
    STALE = "STALE"
    INVALID = "INVALID"
    UNAVAILABLE = "UNAVAILABLE"


class AvailabilityStatus(str, Enum):
    KNOWN = "KNOWN"
    UNKNOWN_LEGACY = "UNKNOWN_LEGACY"


class AssessmentStatus(str, Enum):
    AVAILABLE = "AVAILABLE"
    PARTIAL = "PARTIAL"
    UNAVAILABLE = "UNAVAILABLE"


class RiskLevel(str, Enum):
    NOMINAL = "NOMINAL"
    ELEVATED = "ELEVATED"
    MODERATE = "MODERATE"
    HIGH = "HIGH"
    SEVERE = "SEVERE"
    UNAVAILABLE = "UNAVAILABLE"


class ModelLifecycleStage(str, Enum):
    EXPERIMENTAL = "EXPERIMENTAL"
    SHADOW = "SHADOW"
    CANDIDATE = "CANDIDATE"
    OPERATIONAL = "OPERATIONAL"
    RETIRED = "RETIRED"


class TargetSemantics(str, Enum):
    DST_HOURLY_POINT = "dst:hourly_point_estimate"
    KP_THREE_HOUR_INTERVAL = "kp:three_hour_interval"
    KP_CURRENT_THREE_HOUR_INTERVAL = "kp:current_three_hour_interval"
    KP_INSTANTANEOUS_POINT = "kp:instantaneous_point_estimate_not_3h_interval"


class ReplayPolicy(str, Enum):
    AS_KNOWN_THEN = "as_known_then"
    FINAL_REVISED_TRUTH = "final_revised_truth"


class IncidentStatus(str, Enum):
    OPEN = "OPEN"
    UPDATED = "UPDATED"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    RESOLVED = "RESOLVED"
    EXPIRED = "EXPIRED"


class IncidentKind(str, Enum):
    SPACE_WEATHER = "space_weather"
    DATA_QUALITY = "data_quality"
    ASSESSMENT_UNAVAILABLE = "assessment_unavailable"
    FEED_RECOVERY = "feed_recovery"


class DeliveryStatus(str, Enum):
    PENDING = "PENDING"
    SENT = "SENT"
    FAILED = "FAILED"
    DEAD_LETTER = "DEAD_LETTER"
    SKIPPED = "SKIPPED"
