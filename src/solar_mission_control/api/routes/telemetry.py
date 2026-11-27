"""Strictly read-only telemetry route reading PublishedState."""

from __future__ import annotations

from solar_mission_control.api.dependencies import ApiDependencies
from solar_mission_control.api.response_models import HttpResponse, error_response, json_response


def handle_telemetry(deps: ApiDependencies) -> HttpResponse:
    if deps.published_state is None:
        return error_response(503, "No published telemetry state available")
    snap = deps.published_state.snapshot.to_dict()
    return json_response(200, {
        "publication_id": deps.published_state.publication_id,
        "published_at": deps.published_state.published_at,
        "conditions": snap.get("conditions"),
        "data_quality": snap.get("data_quality"),
        "l1_validation": snap.get("l1_validation"),
        "l1_source_policy": (snap.get("risk") or {}).get("l1_source_policy"),
    })
