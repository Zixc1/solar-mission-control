"""Solar event archive inspection route."""

from __future__ import annotations

from solar_mission_control.api.dependencies import ApiDependencies
from solar_mission_control.api.response_models import HttpResponse, json_response
from solar_mission_control.storage.event_repository import EventRepository


def handle_list_events(deps: ApiDependencies) -> HttpResponse:
    repo = EventRepository(deps.database)
    return json_response(200, {"events": repo.list_events()})
