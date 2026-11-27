"""Per-channel independent alert delivery worker with isolated error capture."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence

import requests

from solar_mission_control.alerting.audit import redact_alert_target
from solar_mission_control.alerting.channels.base import AlertChannel
from solar_mission_control.alerting.dead_letter import DeadLetterManager
from solar_mission_control.alerting.deduplication import build_dedupe_key, is_channel_duplicate
from solar_mission_control.core.clock import utcnow_iso
from solar_mission_control.domain.enums import DeliveryStatus
from solar_mission_control.domain.incidents import AlertIncident, DeliveryRecord
from solar_mission_control.storage.delivery_repository import DeliveryRepository

TransportPostFn = Callable[[str, Dict], tuple[bool, Optional[int], Optional[str]]]


def default_http_post(url: str, payload: Dict) -> tuple[bool, Optional[int], Optional[str]]:
    try:
        resp = requests.post(url, json=payload, timeout=10)
        return (200 <= resp.status_code < 300), resp.status_code, (None if 200 <= resp.status_code < 300 else f"HTTP {resp.status_code}")
    except requests.RequestException as exc:
        return False, None, type(exc).__name__


@dataclass
class DispatchBatchOutcome:
    all_sent: bool
    channel_statuses: Dict[str, str] = field(default_factory=dict)
    errors: Dict[str, str] = field(default_factory=dict)


class DeliveryWorker:
    """Delivers an incident independently across configured channels without cross-channel suppression."""

    def __init__(
        self,
        delivery_repo: DeliveryRepository,
        dead_letter_mgr: DeadLetterManager,
        post_fn: TransportPostFn = default_http_post,
    ) -> None:
        self.delivery_repo = delivery_repo
        self.dead_letter_mgr = dead_letter_mgr
        self.post_fn = post_fn

    def deliver(
        self,
        incident: AlertIncident,
        channels: Sequence[AlertChannel],
        *,
        score: Optional[float] = None,
        dry_run: bool = False,
    ) -> DispatchBatchOutcome:
        if not channels:
            return DispatchBatchOutcome(all_sent=True)

        statuses: Dict[str, str] = {}
        errors: Dict[str, str] = {}
        all_ok = True

        for ch in channels:
            dedupe_key = build_dedupe_key(incident.incident_id, incident.status, ch.name, incident.summary)
            if is_channel_duplicate(self.delivery_repo, dedupe_key):
                statuses[ch.name] = DeliveryStatus.SKIPPED.value
                continue

            deliv_id = hashlib.sha256(f"{dedupe_key}|{utcnow_iso()}".encode("utf-8")).hexdigest()[:16]
            target_redacted = redact_alert_target(ch.target_url)

            # Build per-channel payload inside isolated try/except
            try:
                payload = ch.build_payload(incident, score=score)
            except Exception as exc:
                err_msg = f"Payload build failed: {type(exc).__name__}: {exc}"
                statuses[ch.name] = DeliveryStatus.FAILED.value
                errors[ch.name] = err_msg
                all_ok = False
                self.dead_letter_mgr.record_failure(
                    incident_id=incident.incident_id,
                    channel=ch.name,
                    target=ch.target_url,
                    payload={"incident_id": incident.incident_id, "summary": incident.summary},
                    reason=err_msg,
                )
                self.delivery_repo.upsert_delivery(
                    DeliveryRecord(
                        delivery_id=deliv_id,
                        incident_id=incident.incident_id,
                        channel=ch.name,
                        dedupe_key=dedupe_key,
                        status=DeliveryStatus.DEAD_LETTER.value,
                        attempts=1,
                        last_attempt_at=utcnow_iso(),
                        target_redacted=target_redacted,
                        error=err_msg,
                    )
                )
                continue

            if dry_run:
                statuses[ch.name] = "DRY_RUN"
                continue

            ok, code, err_text = self.post_fn(ch.target_url, payload)
            now_ts = utcnow_iso()
            if ok:
                statuses[ch.name] = DeliveryStatus.SENT.value
                self.delivery_repo.upsert_delivery(
                    DeliveryRecord(
                        delivery_id=deliv_id,
                        incident_id=incident.incident_id,
                        channel=ch.name,
                        dedupe_key=dedupe_key,
                        status=DeliveryStatus.SENT.value,
                        attempts=1,
                        last_attempt_at=now_ts,
                        target_redacted=target_redacted,
                        response_code=code,
                    )
                )
            else:
                all_ok = False
                reason = err_text or "Delivery failed"
                statuses[ch.name] = DeliveryStatus.DEAD_LETTER.value
                errors[ch.name] = reason
                self.dead_letter_mgr.record_failure(
                    incident_id=incident.incident_id,
                    channel=ch.name,
                    target=ch.target_url,
                    payload=payload,
                    reason=reason,
                )
                self.delivery_repo.upsert_delivery(
                    DeliveryRecord(
                        delivery_id=deliv_id,
                        incident_id=incident.incident_id,
                        channel=ch.name,
                        dedupe_key=dedupe_key,
                        status=DeliveryStatus.DEAD_LETTER.value,
                        attempts=1,
                        last_attempt_at=now_ts,
                        target_redacted=target_redacted,
                        error=reason,
                        response_code=code,
                    )
                )

        return DispatchBatchOutcome(all_sent=all_ok, channel_statuses=statuses, errors=errors)
