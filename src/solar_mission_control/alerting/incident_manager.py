"""Persistent alert incident lifecycle manager (OPEN -> UPDATED -> ACKNOWLEDGED -> RESOLVED -> EXPIRED)."""

from __future__ import annotations

import hashlib
from datetime import timedelta
from typing import List, Optional, Tuple

from solar_mission_control.alerting.hysteresis import HysteresisFilter
from solar_mission_control.alerting.rules import CandidateIncidentSignal
from solar_mission_control.config.models import AlertingConfig
from solar_mission_control.core.clock import utcnow
from solar_mission_control.domain.enums import IncidentKind, IncidentStatus
from solar_mission_control.domain.incidents import AlertIncident
from solar_mission_control.processing.timestamps import parse_utc_timestamp
from solar_mission_control.storage.incident_repository import IncidentRepository


class IncidentManager:
    """Manages incident state transitions, hysteresis, stale expiry, and recovery events."""

    def __init__(self, repo: IncidentRepository, config: AlertingConfig) -> None:
        self.repo = repo
        self.config = config
        self.hysteresis = HysteresisFilter(trigger_score=20.0, margin=config.hysteresis_margin)

    def reconcile(
        self,
        signals: List[CandidateIncidentSignal],
        *,
        current_risk_score: Optional[float] = None,
    ) -> Tuple[List[AlertIncident], List[AlertIncident]]:
        """Update persistent incidents from current signals and return ``(active, notifications_due)``."""
        now = utcnow()
        now_iso = now.isoformat()
        exp_iso = (now + timedelta(seconds=max(60, int(self.config.stale_expiry_seconds)))).isoformat()

        existing_active = self.repo.list_incidents(active_only=True)
        existing_by_fp = {inc.fingerprint: inc for inc in existing_active}
        seen_fps = set()
        notifications_due: List[AlertIncident] = []

        # 1. Open or update incidents for present signals
        for sig in signals:
            seen_fps.add(sig.fingerprint)
            prev = existing_by_fp.get(sig.fingerprint)
            if prev is None:
                inc_id = hashlib.sha256(f"{sig.fingerprint}|{now_iso}".encode("utf-8")).hexdigest()[:16]
                inc = AlertIncident(
                    incident_id=inc_id,
                    fingerprint=sig.fingerprint,
                    kind=sig.kind.value,
                    title=sig.title,
                    status=IncidentStatus.OPEN.value,
                    scientific_severity=sig.scientific_severity,
                    data_quality_severity=sig.data_quality_severity,
                    opened_at=now_iso,
                    updated_at=now_iso,
                    expires_at=exp_iso,
                    evidence_window_start=now_iso,
                    evidence_window_end=now_iso,
                    selected_source=sig.selected_source,
                    measurement_quality=sig.measurement_quality,
                    assessment_status=sig.assessment_status,
                    summary=sig.summary,
                    details=sig.details,
                )
                self.repo.upsert_incident(inc)
                notifications_due.append(inc)
            else:
                changed = (
                    prev.summary != sig.summary
                    or prev.scientific_severity != sig.scientific_severity
                    or prev.data_quality_severity != sig.data_quality_severity
                )
                new_status = (
                    prev.status
                    if prev.status == IncidentStatus.ACKNOWLEDGED.value
                    else (IncidentStatus.UPDATED.value if changed else prev.status)
                )
                inc = AlertIncident(
                    incident_id=prev.incident_id,
                    fingerprint=prev.fingerprint,
                    kind=prev.kind,
                    title=sig.title,
                    status=new_status,
                    scientific_severity=sig.scientific_severity,
                    data_quality_severity=sig.data_quality_severity,
                    opened_at=prev.opened_at,
                    updated_at=now_iso,
                    acknowledged_at=prev.acknowledged_at,
                    acknowledged_by=prev.acknowledged_by,
                    expires_at=exp_iso,
                    evidence_window_start=prev.evidence_window_start or prev.opened_at,
                    evidence_window_end=now_iso,
                    selected_source=sig.selected_source,
                    measurement_quality=sig.measurement_quality,
                    assessment_status=sig.assessment_status,
                    summary=sig.summary,
                    details=sig.details,
                )
                self.repo.upsert_incident(inc)
                if changed and prev.status != IncidentStatus.ACKNOWLEDGED.value:
                    notifications_due.append(inc)

        # 2. Resolve or expire previously active incidents whose condition cleared
        for fp, prev in existing_by_fp.items():
            if fp in seen_fps:
                continue
            # Apply hysteresis to space weather risk drop
            if (
                prev.kind == IncidentKind.SPACE_WEATHER.value
                and current_risk_score is not None
                and self.hysteresis.should_stay_open(current_risk_score)
            ):
                continue

            exp_dt = parse_utc_timestamp(prev.expires_at)
            expired = exp_dt is not None and now >= exp_dt and prev.status == IncidentStatus.ACKNOWLEDGED.value
            final_status = IncidentStatus.EXPIRED.value if expired else IncidentStatus.RESOLVED.value
            resolved = AlertIncident(
                incident_id=prev.incident_id,
                fingerprint=prev.fingerprint,
                kind=IncidentKind.FEED_RECOVERY.value if prev.kind in {IncidentKind.DATA_QUALITY.value, IncidentKind.ASSESSMENT_UNAVAILABLE.value} else prev.kind,
                title=f"RESOLVED: {prev.title}",
                status=final_status,
                scientific_severity=prev.scientific_severity,
                data_quality_severity="OK" if final_status == IncidentStatus.RESOLVED.value else prev.data_quality_severity,
                opened_at=prev.opened_at,
                updated_at=now_iso,
                resolved_at=now_iso,
                acknowledged_at=prev.acknowledged_at,
                acknowledged_by=prev.acknowledged_by,
                expires_at=prev.expires_at,
                evidence_window_start=prev.evidence_window_start,
                evidence_window_end=now_iso,
                selected_source=prev.selected_source,
                measurement_quality=prev.measurement_quality,
                assessment_status=prev.assessment_status,
                summary=f"Recovered / cleared at {now_iso} (previous: {prev.summary})",
                details=prev.details,
            )
            self.repo.upsert_incident(resolved)
            notifications_due.append(resolved)

        return self.repo.list_incidents(active_only=True), notifications_due

    def acknowledge(self, incident_id: str, operator: str) -> Optional[AlertIncident]:
        inc = self.repo.get_by_id(incident_id)
        if inc is None:
            return None
        now_iso = utcnow().isoformat()
        ack = AlertIncident(
            incident_id=inc.incident_id,
            fingerprint=inc.fingerprint,
            kind=inc.kind,
            title=inc.title,
            status=IncidentStatus.ACKNOWLEDGED.value,
            scientific_severity=inc.scientific_severity,
            data_quality_severity=inc.data_quality_severity,
            opened_at=inc.opened_at,
            updated_at=now_iso,
            resolved_at=inc.resolved_at,
            acknowledged_at=now_iso,
            acknowledged_by=operator,
            expires_at=inc.expires_at,
            evidence_window_start=inc.evidence_window_start,
            evidence_window_end=inc.evidence_window_end,
            selected_source=inc.selected_source,
            measurement_quality=inc.measurement_quality,
            assessment_status=inc.assessment_status,
            summary=inc.summary,
            details=inc.details,
        )
        self.repo.upsert_incident(ack)
        return ack
