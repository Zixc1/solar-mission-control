"""Offline liveness and readiness health probes (never perform network calls)."""

from __future__ import annotations

from typing import Any, Dict, Optional

from solar_mission_control.core.capabilities import detect_capabilities
from solar_mission_control.core.clock import utcnow_iso
from solar_mission_control.domain.snapshots import PublishedState
from solar_mission_control.storage.database import Database


def liveness_check() -> Dict[str, Any]:
    caps = detect_capabilities()
    return {
        "status": "ok",
        "version": caps.version,
        "python": caps.python_version,
        "timestamp": utcnow_iso(),
        "capabilities": caps.modules,
    }


def readiness_check(db: Optional[Database], published_state: Optional[PublishedState]) -> Dict[str, Any]:
    db_ok = bool(db is not None and db.integrity_check())
    has_state = published_state is not None
    ready = db_ok and has_state
    return {
        "ready": ready,
        "database_ok": db_ok,
        "published_state_available": has_state,
        "publication_id": published_state.publication_id if published_state else None,
        "timestamp": utcnow_iso(),
    }
