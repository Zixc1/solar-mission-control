"""Generic webhook alert channel."""

from __future__ import annotations

from typing import Any, Dict, Optional

from solar_mission_control.alerting.channels.base import AlertChannel, format_incident_message
from solar_mission_control.domain.incidents import AlertIncident
from solar_mission_control.reporting.formatting import format_number


class GenericWebhookChannel(AlertChannel):
    name = "generic"

    def __init__(self, webhook_url: str) -> None:
        self._url = webhook_url

    @property
    def target_url(self) -> str:
        return self._url

    def build_payload(self, incident: AlertIncident, score: Optional[float] = None) -> Dict[str, Any]:
        return {
            "incident_id": incident.incident_id,
            "status": incident.status,
            "kind": incident.kind,
            "title": incident.title,
            "risk_score_display": format_number(score, ".0f") if score is not None else "N/A — assessment incomplete",
            "scientific_severity": incident.scientific_severity,
            "data_quality_severity": incident.data_quality_severity,
            "selected_source": incident.selected_source,
            "assessment_status": incident.assessment_status,
            "message": format_incident_message(incident, score),
        }
