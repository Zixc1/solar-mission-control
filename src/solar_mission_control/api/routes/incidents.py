"""Alert incidents query and acknowledgement routes."""

from __future__ import annotations

from solar_mission_control.api.dependencies import ApiDependencies
from solar_mission_control.api.response_models import HttpResponse, error_response, json_response


def handle_list_incidents(deps: ApiDependencies) -> HttpResponse:
    incidents = [i.to_dict() for i in deps.incident_repo.list_incidents(active_only=False)]
    return json_response(200, {"incidents": incidents})


def handle_acknowledge_incident(deps: ApiDependencies, method: str, incident_id: str, operator: str = "operator") -> HttpResponse:
    if method != "POST":
        return error_response(405, "Method Not Allowed: use POST")
    ack = deps.incident_manager.acknowledge(incident_id, operator)
    if ack is None:
        return error_response(404, f"Incident not found: {incident_id}")
    return json_response(200, {"incident": ack.to_dict()})
