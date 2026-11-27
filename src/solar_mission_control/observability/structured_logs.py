"""Secret-redacted structured JSON operational event logging."""

from __future__ import annotations

import json
import logging
from typing import Any

from solar_mission_control.core.clock import utcnow_iso
from solar_mission_control.core.logging_config import redact_secrets

logger = logging.getLogger("solar_mission_control.events")


def log_operational_event(event: str, **fields: Any) -> None:
    record = {"timestamp": utcnow_iso(), "event": event, **fields}
    logger.info(redact_secrets(json.dumps(record, sort_keys=True, default=str)))
