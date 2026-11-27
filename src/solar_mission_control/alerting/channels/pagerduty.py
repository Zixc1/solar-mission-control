"""PagerDuty Events v2 alert channel (triggers on OPEN/UPDATED, resolves on RESOLVED)."""

from __future__ import annotations

from typing import Any, Dict, Optional

from solar_mission_control.alerting.channels.base import AlertChannel
from solar_mission_control.domain.enums import IncidentStatus
from solar_mission_control.domain.incidents import AlertIncident
from solar_mission_control.reporting.formatting import format_number


class PagerDutyChannel(AlertChannel):
    name = "pagerduty"
    EVENTS_V2_URL = "https://events.pagerduty.com/v2/enqueue"

    def __init__(self, routing_key: str) -> None:
        self._routing_key = routing_key

    @property
    def target_url(self) -> str:
        return self.EVENTS_V2_URL

    def build_payload(self, incident: AlertIncident, score: Optional[float] = None) -> Dict[str, Any]:
        action = "resolve" if incident.status in {IncidentStatus.RESOLVED.value, IncidentStatus.EXPIRED.value} else "trigger"
        sev_map = {"SEVERE": "critical", "HIGH": "error", "MODERATE": "warning", "ELEVATED": "info"}
        pd_sev = sev_map.get((incident.scientific_severity or "").upper(), "warning")
        return {
            "routing_key": self._routing_key,
            "event_action": action,
            "dedup_key": incident.fingerprint,
            "payload": {
                "summary": f"[{incident.status}] {incident.title} (score={format_number(score, '.0f')})",
                "source": incident.selected_source or "solar-mission-control",
                "severity": pd_sev,
                "custom_details": {
                    "incident_id": incident.incident_id,
                    "kind": incident.kind,
                    "assessment_status": incident.assessment_status,
                    "measurement_quality": incident.measurement_quality,
                    "summary": incident.summary,
                },
            },
        }
