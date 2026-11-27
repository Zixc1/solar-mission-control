"""Liveness health routes."""

from __future__ import annotations

from solar_mission_control.api.dependencies import ApiDependencies
from solar_mission_control.api.response_models import HttpResponse, json_response
from solar_mission_control.observability.health_checks import liveness_check


def handle_health(deps: ApiDependencies) -> HttpResponse:
    return json_response(200, liveness_check())
