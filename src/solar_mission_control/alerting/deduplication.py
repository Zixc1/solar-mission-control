"""Per-channel alert deduplication key builder and check."""

from __future__ import annotations

import hashlib

from solar_mission_control.storage.delivery_repository import DeliveryRepository


def build_dedupe_key(incident_id: str, status: str, channel: str, evidence_tag: str = "") -> str:
    """Build deterministic per-channel deduplication key."""
    raw = f"{incident_id}|{status}|{channel}|{evidence_tag}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def is_channel_duplicate(delivery_repo: DeliveryRepository, dedupe_key: str) -> bool:
    return delivery_repo.has_sent_dedupe_key(dedupe_key)
