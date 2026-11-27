"""Constant-time bearer token authentication for standalone and service profiles."""

from __future__ import annotations

import hmac
from typing import Mapping, Optional

from solar_mission_control.config.validation import is_loopback_host


def extract_bearer_token(headers: Mapping[str, str]) -> Optional[str]:
    lowered = {k.lower(): v for k, v in headers.items()}
    auth = lowered.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    alt = lowered.get("x-smc-token", "").strip()
    return alt or None


def is_authenticated(headers: Mapping[str, str], expected_token: str) -> bool:
    """Validate bearer token in constant time; returns False if no token configured."""
    if not expected_token:
        return False
    provided = extract_bearer_token(headers)
    if not provided:
        return False
    return hmac.compare_digest(provided.encode("utf-8"), expected_token.encode("utf-8"))


def requires_token_for_host(host: str, explicit_token: str) -> bool:
    """Non-loopback binds always require a configured API token."""
    return (not is_loopback_host(host)) or bool(explicit_token)
