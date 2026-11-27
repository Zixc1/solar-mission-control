"""Data retention and cleanup policies for telemetry, raw archives, and operational runs."""

from __future__ import annotations

from datetime import timedelta
from typing import Dict

from solar_mission_control.core.clock import utcnow
from solar_mission_control.storage.database import Database
from solar_mission_control.storage.transactions import transaction


def prune_expired_telemetry(db: Database, retention_days: int = 90) -> Dict[str, int]:
    """Delete telemetry older than ``retention_days`` while preserving forecast verification archives."""
    cutoff = (utcnow() - timedelta(days=max(1, int(retention_days)))).isoformat()
    counts: Dict[str, int] = {}
    with transaction(db) as conn:
        for table, col in (
            ("ts_xray", "timestamp"),
            ("ts_protons", "timestamp"),
            ("ts_solar_wind", "timestamp"),
            ("ts_kp", "timestamp"),
            ("ts_dst", "timestamp"),
            ("ts_despike_log", "recorded_at"),
            ("solar_events", "retrieved_at"),
        ):
            cur = conn.execute(f"DELETE FROM {table} WHERE {col} < ?", (cutoff,))
            counts[table] = cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
    return counts
