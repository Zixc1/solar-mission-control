"""Alerting package exports."""

from solar_mission_control.alerting.audit import redact_alert_target, sanitize_alert_payload
from solar_mission_control.alerting.dead_letter import DeadLetterManager
from solar_mission_control.alerting.deduplication import build_dedupe_key, is_channel_duplicate
from solar_mission_control.alerting.delivery_worker import DeliveryWorker, DispatchBatchOutcome
from solar_mission_control.alerting.dispatcher import AlertDispatcher, build_channels_from_config
from solar_mission_control.alerting.hysteresis import HysteresisFilter
from solar_mission_control.alerting.incident_manager import IncidentManager
from solar_mission_control.alerting.rules import CandidateIncidentSignal, evaluate_snapshot_signals

__all__ = [
    "AlertDispatcher",
    "CandidateIncidentSignal",
    "DeadLetterManager",
    "DeliveryWorker",
    "DispatchBatchOutcome",
    "HysteresisFilter",
    "IncidentManager",
    "build_channels_from_config",
    "build_dedupe_key",
    "evaluate_snapshot_signals",
    "is_channel_duplicate",
    "redact_alert_target",
    "sanitize_alert_payload",
]
