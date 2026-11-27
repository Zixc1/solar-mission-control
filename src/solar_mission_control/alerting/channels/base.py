"""Base alert channel adapter interface with safe formatting."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, Optional

from solar_mission_control.domain.incidents import AlertIncident
from solar_mission_control.reporting.formatting import format_number


def format_incident_message(incident: AlertIncident, score: Optional[float] = None) -> str:
    """Format canonical operator message never coercing missing scores to zero."""
    score_str = f"{format_number(score, '.0f')}/100" if score is not None else "N/A — Risk Assessment (Incomplete)"
    return (
        f"Incident: {incident.title}\n"
        f"Status: {incident.status}\n"
        f"Kind: {incident.kind}\n"
        f"Risk Score: {score_str}\n"
        f"Scientific Severity: {incident.scientific_severity or 'N/A'}\n"
        f"Data Quality: {incident.data_quality_severity}\n"
        f"Selected Source: {incident.selected_source or 'N/A'}\n"
        f"Measurement Quality: {incident.measurement_quality}\n"
        f"Assessment Status: {incident.assessment_status}\n"
        f"Summary: {incident.summary}"
    )


class AlertChannel(ABC):
    """Base contract for independent alert destination builders and senders."""

    name: str = "base"

    @property
    @abstractmethod
    def target_url(self) -> str:
        """Destination URL or token target (redacted before persistence/logs)."""

    @abstractmethod
    def build_payload(self, incident: AlertIncident, score: Optional[float] = None) -> Dict[str, Any]:
        """Build channel-specific JSON payload without side effects."""
