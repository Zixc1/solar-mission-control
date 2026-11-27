"""Per-channel delivery state and dead-letter audit SQLite repository."""

from __future__ import annotations

from typing import List, Optional

from solar_mission_control.domain.incidents import DeadLetterRecord, DeliveryRecord
from solar_mission_control.storage.database import Database
from solar_mission_control.storage.transactions import transaction


class DeliveryRepository:
    """Tracks per-channel alert deliveries, deduplication keys, and dead letters."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def has_sent_dedupe_key(self, dedupe_key: str) -> bool:
        with self.db.connect(readonly=True) as conn:
            row = conn.execute(
                "SELECT 1 FROM alert_deliveries WHERE dedupe_key = ? AND status = 'SENT'",
                (dedupe_key,),
            ).fetchone()
        return row is not None

    def upsert_delivery(self, record: DeliveryRecord) -> None:
        with transaction(self.db) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO alert_deliveries (
                    delivery_id, incident_id, channel, dedupe_key, status,
                    attempts, last_attempt_at, target_redacted, error, response_code
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.delivery_id,
                    record.incident_id,
                    record.channel,
                    record.dedupe_key,
                    record.status,
                    record.attempts,
                    record.last_attempt_at,
                    record.target_redacted,
                    record.error,
                    record.response_code,
                ),
            )

    def list_deliveries(self, incident_id: Optional[str] = None, limit: int = 200) -> List[DeliveryRecord]:
        with self.db.connect(readonly=True) as conn:
            if incident_id:
                rows = conn.execute(
                    "SELECT * FROM alert_deliveries WHERE incident_id = ? ORDER BY last_attempt_at DESC LIMIT ?",
                    (incident_id, int(limit)),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM alert_deliveries ORDER BY last_attempt_at DESC LIMIT ?",
                    (int(limit),),
                ).fetchall()
        return [DeliveryRecord(**dict(r)) for r in rows]

    def record_dead_letter(self, record: DeadLetterRecord) -> None:
        with transaction(self.db) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO alert_dead_letters (
                    dead_letter_id, incident_id, channel, target_redacted, payload_json,
                    failure_reason, created_at, replayed_at, replay_operator, replay_status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.dead_letter_id,
                    record.incident_id,
                    record.channel,
                    record.target_redacted,
                    record.payload_json,
                    record.failure_reason,
                    record.created_at,
                    record.replayed_at,
                    record.replay_operator,
                    record.replay_status,
                ),
            )

    def list_dead_letters(self, unplayed_only: bool = False, limit: int = 200) -> List[DeadLetterRecord]:
        with self.db.connect(readonly=True) as conn:
            if unplayed_only:
                rows = conn.execute(
                    "SELECT * FROM alert_dead_letters WHERE replayed_at IS NULL ORDER BY created_at DESC LIMIT ?",
                    (int(limit),),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM alert_dead_letters ORDER BY created_at DESC LIMIT ?",
                    (int(limit),),
                ).fetchall()
        return [DeadLetterRecord(**dict(r)) for r in rows]

    def mark_dead_letter_replayed(
        self,
        dead_letter_id: str,
        replayed_at: str,
        operator: str,
        status: str,
    ) -> None:
        with transaction(self.db) as conn:
            conn.execute(
                """
                UPDATE alert_dead_letters
                SET replayed_at = ?, replay_operator = ?, replay_status = ?
                WHERE dead_letter_id = ?
                """,
                (replayed_at, operator, status, dead_letter_id),
            )
