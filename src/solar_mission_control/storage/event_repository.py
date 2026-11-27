"""Solar event persistence repository (flares, CMEs, CMEAnalysis, storms, shocks, SEPs)."""

from __future__ import annotations

import json
from typing import Any, Dict, Iterable, List, Optional

from solar_mission_control.core.clock import utcnow_iso
from solar_mission_control.domain.telemetry import WriteResult
from solar_mission_control.storage.database import Database
from solar_mission_control.storage.transactions import transaction


class EventRepository:
    """Persists DONKI and SWPC event records idempotently."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def save_events(
        self,
        event_type: str,
        events: Iterable[Dict[str, Any]],
        *,
        id_key: str = "id",
        time_key: str = "time",
        payload_hash: Optional[str] = None,
    ) -> WriteResult:
        items = list(events)
        if not items:
            return WriteResult(changed=0, attempted=0)
        ret = utcnow_iso()
        changed = 0
        with transaction(self.db) as conn:
            for idx, item in enumerate(items):
                ev_id = str(item.get(id_key) or item.get("activity_id") or item.get("flare_id") or item.get("gst_id") or f"{event_type}-{idx}")
                ev_time = item.get(time_key) or item.get("start_time") or item.get("begin_time") or item.get("event_time")
                cur = conn.execute(
                    """
                    INSERT OR REPLACE INTO solar_events
                    (event_type, event_id, event_time, payload_json, retrieved_at, payload_hash)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (event_type, ev_id, str(ev_time) if ev_time else None, json.dumps(item, sort_keys=True, default=str), ret, payload_hash),
                )
                if cur.rowcount and cur.rowcount > 0:
                    changed += 1
        return WriteResult(changed=changed, attempted=len(items))

    def list_events(self, event_type: Optional[str] = None, limit: int = 200) -> List[Dict[str, Any]]:
        with self.db.connect(readonly=True) as conn:
            if event_type:
                rows = conn.execute(
                    "SELECT * FROM solar_events WHERE event_type = ? ORDER BY event_time DESC LIMIT ?",
                    (event_type, int(limit)),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM solar_events ORDER BY event_time DESC LIMIT ?",
                    (int(limit),),
                ).fetchall()
        out = []
        for r in rows:
            item = dict(r)
            item["payload"] = json.loads(item.pop("payload_json"))
            out.append(item)
        return out
