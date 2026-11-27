"""Alert incident persistence repository."""

from __future__ import annotations

import json
from typing import List, Optional

from solar_mission_control.domain.incidents import AlertIncident
from solar_mission_control.storage.database import Database
from solar_mission_control.storage.transactions import transaction


class IncidentRepository:
    """Persists and queries persistent alert incidents across cycles."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def upsert_incident(self, incident: AlertIncident) -> None:
        with transaction(self.db) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO alert_incidents (
                    incident_id, fingerprint, kind, title, status,
                    scientific_severity, data_quality_severity,
                    opened_at, updated_at, resolved_at, acknowledged_at, acknowledged_by, expires_at,
                    evidence_window_start, evidence_window_end, selected_source,
                    measurement_quality, assessment_status, summary, details_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    incident.incident_id,
                    incident.fingerprint,
                    incident.kind,
                    incident.title,
                    incident.status,
                    incident.scientific_severity,
                    incident.data_quality_severity,
                    incident.opened_at,
                    incident.updated_at,
                    incident.resolved_at,
                    incident.acknowledged_at,
                    incident.acknowledged_by,
                    incident.expires_at,
                    incident.evidence_window_start,
                    incident.evidence_window_end,
                    incident.selected_source,
                    incident.measurement_quality,
                    incident.assessment_status,
                    incident.summary,
                    json.dumps(incident.details, sort_keys=True, default=str),
                ),
            )

    def get_active_by_fingerprint(self, fingerprint: str) -> Optional[AlertIncident]:
        with self.db.connect(readonly=True) as conn:
            row = conn.execute(
                """
                SELECT * FROM alert_incidents
                WHERE fingerprint = ? AND status IN ('OPEN', 'UPDATED', 'ACKNOWLEDGED')
                ORDER BY updated_at DESC LIMIT 1
                """,
                (fingerprint,),
            ).fetchone()
        return self._row_to_incident(row) if row else None

    def get_by_id(self, incident_id: str) -> Optional[AlertIncident]:
        with self.db.connect(readonly=True) as conn:
            row = conn.execute("SELECT * FROM alert_incidents WHERE incident_id = ?", (incident_id,)).fetchone()
        return self._row_to_incident(row) if row else None

    def list_incidents(self, active_only: bool = False, limit: int = 100) -> List[AlertIncident]:
        with self.db.connect(readonly=True) as conn:
            if active_only:
                rows = conn.execute(
                    "SELECT * FROM alert_incidents WHERE status IN ('OPEN', 'UPDATED', 'ACKNOWLEDGED') ORDER BY updated_at DESC LIMIT ?",
                    (int(limit),),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM alert_incidents ORDER BY updated_at DESC LIMIT ?",
                    (int(limit),),
                ).fetchall()
        return [self._row_to_incident(r) for r in rows]

    @staticmethod
    def _row_to_incident(row: object) -> AlertIncident:
        r = dict(row)  # type: ignore[arg-type]
        return AlertIncident(
            incident_id=r["incident_id"],
            fingerprint=r["fingerprint"],
            kind=r["kind"],
            title=r["title"],
            status=r["status"],
            scientific_severity=r["scientific_severity"],
            data_quality_severity=r["data_quality_severity"],
            opened_at=r["opened_at"],
            updated_at=r["updated_at"],
            resolved_at=r["resolved_at"],
            acknowledged_at=r["acknowledged_at"],
            acknowledged_by=r["acknowledged_by"],
            expires_at=r["expires_at"],
            evidence_window_start=r["evidence_window_start"],
            evidence_window_end=r["evidence_window_end"],
            selected_source=r["selected_source"],
            measurement_quality=r["measurement_quality"],
            assessment_status=r["assessment_status"],
            summary=r["summary"],
            details=json.loads(r["details_json"] or "{}"),
        )
