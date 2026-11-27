"""Bounded SSE event replay buffer supporting Last-Event-ID reconnection."""

from __future__ import annotations

from collections import deque
from threading import Lock
from typing import Deque, List, Optional

from solar_mission_control.streaming.event_models import StreamEvent


class EventReplayBuffer:
    """Thread-safe bounded ring buffer of recent SSE StreamEvents."""

    def __init__(self, maxlen: int = 200) -> None:
        self._buf: Deque[StreamEvent] = deque(maxlen=max(1, int(maxlen)))
        self._lock = Lock()

    def append(self, event: StreamEvent) -> None:
        with self._lock:
            self._buf.append(event)

    def since(self, last_event_id: Optional[str]) -> List[StreamEvent]:
        """Return events occurring strictly after ``last_event_id`` (or all buffered if unknown/None)."""
        with self._lock:
            items = list(self._buf)
        if not last_event_id:
            return items
        for idx, ev in enumerate(items):
            if ev.event_id == last_event_id:
                return items[idx + 1:]
        return items
