"""Secret redaction and sanitization for alert audit logs and dead letters."""

from __future__ import annotations

import copy
from typing import Any, Dict

from solar_mission_control.transport.redaction import redact_url

_SENSITIVE_KEYS = frozenset({"webhook_url", "discord_webhook", "slack_webhook", "token", "bot_token", "routing_key", "api_key", "authorization"})


def redact_alert_target(target: str) -> str:
    """Redact webhook credentials, Telegram bot tokens, and PagerDuty routing keys."""
    if not target:
        return "[UNCONFIGURED]"
    if "://" in target:
        return redact_url(target)
    if len(target) <= 6:
        return "[REDACTED]"
    return f"{target[:2]}***[REDACTED]***{target[-2:]}"


def sanitize_alert_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Return a deep copy of ``payload`` with any credential fields redacted."""
    copied = copy.deepcopy(payload)
    def _walk(obj: Any) -> Any:
        if isinstance(obj, dict):
            return {
                k: ("[REDACTED]" if str(k).lower() in _SENSITIVE_KEYS and v else _walk(v))
                for k, v in obj.items()
            }
        if isinstance(obj, list):
            return [_walk(x) for x in obj]
        return obj
    return _walk(copied)
