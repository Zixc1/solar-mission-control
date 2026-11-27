"""Environment variable parsing into structured configuration overrides."""

from __future__ import annotations

import os
from typing import Any, Dict, Mapping, Optional

ENV_MAPPINGS = {
    "SMC_PROFILE": ("general", "profile", str),
    "SMC_RUNTIME_DIR": ("general", "runtime_dir", str),
    "SMC_PRIVATE_DIR": ("general", "private_dir", str),
    "SMC_PUBLISHED_DIR": ("general", "published_dir", str),
    "SMC_LOG_LEVEL": ("general", "log_level", str),
    "SMC_STRUCTURED_LOGS": ("general", "structured_logs", "bool"),
    "SMC_RETENTION_DAYS": ("general", "retention_days", int),
    "NASA_API_KEY": ("acquisition", "nasa_api_key", str),
    "SMC_PUBLIC_ARTIFACTS": ("publication", "public_artifacts", "bool"),
    "SMC_HOST": ("service", "host", str),
    "SMC_PORT": ("service", "port", int),
    "SMC_API_TOKEN": ("service", "api_token", str),
    "SMC_CORS_ORIGIN": ("service", "cors_origin", str),
    "SMC_REQUIRE_AUTH_FOR_ARTIFACTS": ("service", "require_auth_for_artifacts", "bool"),
    "SMC_WEBHOOK_URL": ("alerting", "webhook_url", str),
    "SMC_DISCORD_WEBHOOK": ("alerting", "discord_webhook", str),
    "SMC_SLACK_WEBHOOK": ("alerting", "slack_webhook", str),
    "SMC_TELEGRAM_BOT_TOKEN": ("alerting", "telegram_bot_token", str),
    "SMC_TELEGRAM_CHAT_ID": ("alerting", "telegram_chat_id", str),
    "SMC_PAGERDUTY_ROUTING_KEY": ("alerting", "pagerduty_routing_key", str),
    "SMC_ALERTS_ENABLED": ("alerting", "enabled", "bool"),
}


def _parse_bool(raw: str) -> bool:
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def read_environment_overrides(env: Optional[Mapping[str, str]] = None) -> Dict[str, Dict[str, Any]]:
    """Read known SMC environment variables into a nested override dict."""
    source = os.environ if env is None else env
    overrides: Dict[str, Dict[str, Any]] = {}
    for var_name, (section, key, kind) in ENV_MAPPINGS.items():
        if var_name not in source:
            continue
        raw = source[var_name]
        if raw == "":
            continue
        value: Any
        if kind == "bool":
            value = _parse_bool(raw)
        elif kind is int:
            value = int(raw.strip())
        else:
            value = raw.strip()
        overrides.setdefault(section, {})[key] = value
    # Support cloud platforms (Render, Railway, Cloud Run, Fly.io) that inject PORT
    if "port" not in overrides.get("service", {}) and source.get("PORT", "").strip():
        overrides.setdefault("service", {})["port"] = int(source["PORT"].strip())
    return overrides
