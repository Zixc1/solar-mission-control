"""Discord webhook alert channel."""

from __future__ import annotations

from typing import Any, Dict, Optional

from solar_mission_control.alerting.channels.base import AlertChannel, format_incident_message
from solar_mission_control.domain.incidents import AlertIncident
from solar_mission_control.reporting.formatting import format_number


class DiscordChannel(AlertChannel):
    name = "discord"

    def __init__(self, webhook_url: str) -> None:
        self._url = webhook_url

    @property
    def target_url(self) -> str:
        return self._url

    def build_payload(self, incident: AlertIncident, score: Optional[float] = None) -> Dict[str, Any]:
        score_text = f"{format_number(score, '.0f')}/100" if score is not None else "N/A — assessment incomplete"
        return {
            "username": "Solar Mission Control 6.0",
            "embeds": [
                {
                    "title": f"[{incident.status}] {incident.title}",
                    "description": format_incident_message(incident, score),
                    "fields": [
                        {"name": "Risk Score", "value": score_text, "inline": True},
                        {"name": "L1 Source", "value": incident.selected_source or "N/A", "inline": True},
                        {"name": "Assessment", "value": incident.assessment_status, "inline": True},
                    ],
                }
            ],
        }
