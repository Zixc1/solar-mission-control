"""Alert deliveries and dead-letter inspection routes."""

from __future__ import annotations

from solar_mission_control.api.dependencies import ApiDependencies
from solar_mission_control.api.response_models import HttpResponse, json_response


def handle_list_alerts(deps: ApiDependencies) -> HttpResponse:
    return json_response(200, {
        "deliveries": [d.to_dict() for d in deps.delivery_repo.list_deliveries()],
    })


def handle_list_dead_letters(deps: ApiDependencies) -> HttpResponse:
    return json_response(200, {
        "dead_letters": [d.to_dict() for d in deps.delivery_repo.list_dead_letters()],
    })
