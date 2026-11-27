"""Slack incoming webhook alert channel."""

from __future__ import annotations

from typing import Any, Dict, Optional

from solar_mission_control.alerting.channels.base import AlertChannel, format_incident_message
from solar_mission_control.domain.incidents import AlertIncident
from solar_mission_control.reporting.formatting import format_number


class SlackChannel(AlertChannel):
    name = "slack"

    def __init__(self, webhook_url: str) -> None:
        self._url = webhook_url

    @property
    def target_url(self) -> str:
        return self._url

    def build_payload(self, incident: AlertIncident, score: Optional[float] = None) -> Dict[str, Any]:
        heading = (
            f"Solar Mission Control [{incident.status}]: {incident.title} "
            f"({format_number(score, '.0f')}/100)"
            if score is not None
            else f"Solar Mission Control [{incident.status}] — Risk Assessment (Incomplete): {incident.title}"
        )
        return {
            "text": f"{heading}\n{format_incident_message(incident, score)}",
        }
