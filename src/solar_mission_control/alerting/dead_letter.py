"""Audited dead-letter alert storage and operator-attributed replay."""

from __future__ import annotations

import hashlib
import json
from typing import Any, Callable, Dict, List

from solar_mission_control.alerting.audit import redact_alert_target, sanitize_alert_payload
from solar_mission_control.core.clock import utcnow_iso
from solar_mission_control.domain.incidents import DeadLetterRecord
from solar_mission_control.storage.delivery_repository import DeliveryRepository


class DeadLetterManager:
    """Records failed alert deliveries securely and supports audited operator replay."""

    def __init__(self, delivery_repo: DeliveryRepository) -> None:
        self.delivery_repo = delivery_repo

    def record_failure(
        self,
        *,
        incident_id: str,
        channel: str,
        target: str,
        payload: Dict[str, Any],
        reason: str,
    ) -> DeadLetterRecord:
        created = utcnow_iso()
        dl_id = hashlib.sha256(f"{incident_id}|{channel}|{created}".encode("utf-8")).hexdigest()[:16]
        sanitized = sanitize_alert_payload(payload)
        rec = DeadLetterRecord(
            dead_letter_id=dl_id,
            incident_id=incident_id,
            channel=channel,
            target_redacted=redact_alert_target(target),
            payload_json=json.dumps(sanitized, sort_keys=True, default=str),
            failure_reason=reason[:500],
            created_at=created,
        )
        self.delivery_repo.record_dead_letter(rec)
        return rec

    def list_pending(self) -> List[DeadLetterRecord]:
        return self.delivery_repo.list_dead_letters(unplayed_only=True)

    def replay(
        self,
        dead_letter_id: str,
        operator: str,
        send_fn: Callable[[str, Dict[str, Any]], bool],
    ) -> bool:
        """Replay a dead-letter payload with explicit operator audit attribution."""
        all_records = self.delivery_repo.list_dead_letters(unplayed_only=False)
        match = next((r for r in all_records if r.dead_letter_id == dead_letter_id), None)
        if match is None:
            return False
        payload = json.loads(match.payload_json)
        ok = False
        try:
            ok = bool(send_fn(match.channel, payload))
        except Exception:
            ok = False
        self.delivery_repo.mark_dead_letter_replayed(
            dead_letter_id=dead_letter_id,
            replayed_at=utcnow_iso(),
            operator=operator,
            status="REPLAY_SENT" if ok else "REPLAY_FAILED",
        )
        return ok
