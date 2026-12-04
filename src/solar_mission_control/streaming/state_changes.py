"""State diff detector generating named SSE change events between publications."""

from __future__ import annotations

from typing import List, Optional, Tuple

from solar_mission_control.domain.snapshots import PublishedState


def detect_state_changes(
    previous: Optional[PublishedState],
    current: PublishedState,
) -> List[Tuple[str, dict]]:
    events: List[Tuple[str, dict]] = [
        (
            "snapshot_published",
            {
                "publication_id": current.publication_id,
                "run_id": current.snapshot.run_id,
                "published_at": current.published_at,
                "content_hash": current.snapshot.content_hash,
            },
        )
    ]
    cur_risk = current.snapshot.data.get("risk", {})
    prev_risk = previous.snapshot.data.get("risk", {}) if previous else {}
    if previous is None or cur_risk.get("level") != prev_risk.get("level") or cur_risk.get("score") != prev_risk.get("score"):
        events.append((
            "risk_changed",
            {
                "publication_id": current.publication_id,
                "run_id": current.snapshot.run_id,
                "level": cur_risk.get("level"),
                "score": cur_risk.get("score"),
                "available": cur_risk.get("available"),
            },
        ))

    cur_src = (cur_risk.get("l1_source_policy") or {}).get("nowcast_source")
    prev_src = (prev_risk.get("l1_source_policy") or {}).get("nowcast_source")
    if previous is not None and cur_src != prev_src:
        events.append((
            "l1_source_switched",
            {
                "publication_id": current.publication_id,
                "run_id": current.snapshot.run_id,
                "from": prev_src,
                "to": cur_src,
            },
        ))
    return events
