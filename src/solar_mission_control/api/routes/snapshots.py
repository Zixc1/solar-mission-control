"""Read-only published snapshot route."""

from __future__ import annotations

from solar_mission_control.api.dependencies import ApiDependencies
from solar_mission_control.api.response_models import HttpResponse, error_response, json_response


def handle_snapshot(deps: ApiDependencies) -> HttpResponse:
    if deps.published_state is None:
        return error_response(503, "No published snapshot available")
    return json_response(200, deps.published_state.to_dict())
