"""Readiness routes."""

from __future__ import annotations

from solar_mission_control.api.dependencies import ApiDependencies
from solar_mission_control.api.response_models import HttpResponse, json_response
from solar_mission_control.observability.health_checks import readiness_check


def handle_readiness(deps: ApiDependencies) -> HttpResponse:
    res = readiness_check(deps.database, deps.published_state)
    return json_response(200 if res["ready"] else 503, res)
