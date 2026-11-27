"""Authorization matrix separating public liveness probes from protected routes."""

from __future__ import annotations

from solar_mission_control.config.models import AppConfig
from solar_mission_control.config.validation import is_loopback_host

PUBLIC_PATHS = frozenset({"/", "/index.html", "/health", "/api/health"})
ALWAYS_PROTECTED_MUTATIONS = frozenset({"/api/admin/nowcast/recompute", "/api/incidents/acknowledge"})


def is_authorized(path: str, method: str, authenticated: bool, config: AppConfig) -> bool:
    """Enforce authentication policy across standalone and service profiles."""
    if path in PUBLIC_PATHS or path.startswith("/static/"):
        return True
    if method != "GET":
        # Mutations ALWAYS require authentication whenever a token is set OR host is non-loopback
        if config.service.api_token or not is_loopback_host(config.service.host):
            return authenticated
        # In pure local loopback without token configured, still require explicit bearer or reject admin mutations in service profile
        if config.general.profile == "service":
            return authenticated
        return bool(authenticated or is_loopback_host(config.service.host))

    # For GET requests: if api_token is set or non-loopback host, require token on API/metrics/events/releases
    if config.service.api_token or not is_loopback_host(config.service.host):
        if path.startswith("/api/") or path in {"/events", "/metrics"}:
            return authenticated
    return True
