"""Logging setup with secret redaction and optional JSON structured output."""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Dict

from solar_mission_control.core.clock import utcnow_iso

_SECRET_PATTERNS = (
    re.compile(r"(api_key=)[^&\s\"']+", re.IGNORECASE),
    re.compile(r"(Bearer\s+)[A-Za-z0-9._\-+/=]+", re.IGNORECASE),
    re.compile(r"(https://hooks\.slack\.com/services/)[^\s\"']+", re.IGNORECASE),
    re.compile(r"(https://(?:discord|discordapp)\.com/api/webhooks/\d+/)[^\s\"']+", re.IGNORECASE),
    re.compile(r"(https://api\.telegram\.org/bot)[^/\s\"']+", re.IGNORECASE),
    re.compile(r"(\"routing_key\"\s*:\s*\")[^\"]+(\")", re.IGNORECASE),
)


def redact_secrets(text: str) -> str:
    """Redact credentials, webhook tokens, and bearer tokens from log strings."""
    cleaned = text
    for pattern in _SECRET_PATTERNS:
        if pattern.groups == 2:
            cleaned = pattern.sub(r"\1[REDACTED]\2", cleaned)
        else:
            cleaned = pattern.sub(r"\1[REDACTED]", cleaned)
    return cleaned


class RedactingFilter(logging.Filter):
    """Sanitize formatted log messages so secrets never reach log sinks."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_secrets(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    redact_secrets(a) if isinstance(a, str) else a for a in record.args
                )
            elif isinstance(record.args, dict):
                record.args = {
                    k: redact_secrets(v) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
        return True


class JsonFormatter(logging.Formatter):
    """Structured JSON log formatter using the active SMC clock."""

    def format(self, record: logging.LogRecord) -> str:
        payload: Dict[str, Any] = {
            "timestamp": utcnow_iso(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_secrets(record.getMessage()),
        }
        if record.exc_info:
            payload["exception"] = redact_secrets(self.formatException(record.exc_info))
        return json.dumps(payload, ensure_ascii=True)


def configure_logging(level: str = "INFO", structured: bool = False) -> logging.Logger:
    """Configure the root `solar_mission_control` logger idempotently."""
    logger = logging.getLogger("solar_mission_control")
    numeric = getattr(logging, str(level).upper(), logging.INFO)
    logger.setLevel(numeric)
    logger.propagate = False
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.addFilter(RedactingFilter())
        if structured:
            handler.setFormatter(JsonFormatter())
        else:
            handler.setFormatter(
                logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
            )
        logger.addHandler(handler)
    else:
        for handler in logger.handlers:
            if structured:
                handler.setFormatter(JsonFormatter())
            else:
                handler.setFormatter(
                    logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
                )
    return logger
