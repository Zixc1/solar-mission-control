"""Thread-safe pub/sub EventBus bridging publication/incident updates to SSE clients."""

from __future__ import annotations

import queue
from threading import Lock
from typing import Dict, List, Optional, Tuple

from solar_mission_control.core.clock import utcnow_iso
from solar_mission_control.streaming.event_models import StreamEvent
from solar_mission_control.streaming.replay_buffer import EventReplayBuffer


class EventBus:
    """Thread-safe event bus backing SSE subscribers and Last-Event-ID replay."""

    def __init__(self, replay_capacity: int = 200) -> None:
        self.replay_buffer = EventReplayBuffer(maxlen=replay_capacity)
        self._lock = Lock()
        self._seq = 0
        self._subscribers: List[queue.Queue[StreamEvent]] = []

    def publish(self, event_type: str, data: Dict) -> StreamEvent:
        with self._lock:
            self._seq += 1
            ev = StreamEvent(
                event_id=f"ev-{self._seq}",
                event_type=event_type,
                timestamp=utcnow_iso(),
                data=dict(data),
            )
            subs = list(self._subscribers)
        self.replay_buffer.append(ev)
        for q in subs:
            try:
                q.put_nowait(ev)
            except queue.Full:
                pass
        return ev

    def subscribe(self, last_event_id: Optional[str] = None) -> Tuple[queue.Queue[StreamEvent], List[StreamEvent]]:
        q: queue.Queue[StreamEvent] = queue.Queue(maxsize=256)
        with self._lock:
            self._subscribers.append(q)
        backlog = self.replay_buffer.since(last_event_id) if last_event_id else []
        return q, backlog

    def unsubscribe(self, q: queue.Queue[StreamEvent]) -> None:
        with self._lock:
            if q in self._subscribers:
                self._subscribers.remove(q)

    def subscriber_count(self) -> int:
        with self._lock:
            return len(self._subscribers)
