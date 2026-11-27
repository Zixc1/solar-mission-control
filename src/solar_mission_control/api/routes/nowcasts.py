"""Read-only nowcast GET route + authenticated POST recompute action (405 on GET)."""

from __future__ import annotations

from solar_mission_control.api.dependencies import ApiDependencies
from solar_mission_control.api.response_models import HttpResponse, error_response, json_response


def handle_get_nowcast(deps: ApiDependencies) -> HttpResponse:
    """Strictly read-only: NEVER retrains models or issues unarchived forecasts on GET."""
    if deps.published_state is None:
        return json_response(200, {
            "available": False,
            "reason": "no_published_state",
            "predictions": {},
        })
    snap = deps.published_state.snapshot.to_dict()
    nowcast = dict(snap.get("nowcast") or {})
    nowcast["read_only"] = True
    nowcast["publication_id"] = deps.published_state.publication_id
    return json_response(200, nowcast)


def handle_recompute_nowcast(deps: ApiDependencies, method: str) -> HttpResponse:
    if method != "POST":
        return error_response(405, "Method Not Allowed: use POST for admin nowcast recompute")
    if deps.recompute_callback is None:
        return error_response(501, "Recompute handler not wired")
    updated = deps.recompute_callback()
    deps.published_state = updated
    return json_response(200, {
        "recomputed": True,
        "publication_id": updated.publication_id,
        "nowcast": updated.snapshot.to_dict().get("nowcast"),
    })
