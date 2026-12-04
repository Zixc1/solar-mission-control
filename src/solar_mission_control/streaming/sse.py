"""SSE stream generator supporting Last-Event-ID replay and bounded test iteration."""

from __future__ import annotations

import queue
from typing import Iterator, Optional

from solar_mission_control.core.clock import utcnow_iso
from solar_mission_control.streaming.event_bus import EventBus
from solar_mission_control.streaming.event_models import StreamEvent


def iter_sse_chunks(
    bus: EventBus,
    *,
    last_event_id: Optional[str] = None,
    heartbeat_seconds: float = 15.0,
    max_events: Optional[int] = None,
    snapshot_only: bool = False,
) -> Iterator[bytes]:
    """Yield UTF-8 encoded SSE frames with backlog replay and clean subscription cleanup."""
    q, backlog = bus.subscribe(last_event_id=last_event_id)
    sent = 0
    try:
        # Initial heartbeat / hello frame
        hello = StreamEvent(event_id="hello", event_type="heartbeat", timestamp=utcnow_iso(), data={"status": "connected"})
        yield hello.to_sse().encode("utf-8")

        for ev in backlog:
            yield ev.to_sse().encode("utf-8")
            sent += 1
            if max_events is not None and sent >= max_events:
                return

        if snapshot_only:
            return

        while True:
            if max_events is not None and sent >= max_events:
                return
            try:
                ev = q.get(timeout=heartbeat_seconds)
                yield ev.to_sse().encode("utf-8")
                sent += 1
            except queue.Empty:
                yield b": heartbeat\n\n"
    finally:
        bus.unsubscribe(q)
