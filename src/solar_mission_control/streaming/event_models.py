"""SSE stream event contract."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any, Dict


@dataclass(frozen=True)
class StreamEvent:
    event_id: str
    event_type: str
    timestamp: str
    data: Dict[str, Any] = field(default_factory=dict)

    def to_sse(self) -> str:
        payload = json.dumps(self.data, sort_keys=True, default=str)
        return f"id: {self.event_id}\nevent: {self.event_type}\ndata: {payload}\n\n"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
