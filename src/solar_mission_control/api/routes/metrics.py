"""Prometheus metrics route."""

from __future__ import annotations

from solar_mission_control.api.dependencies import ApiDependencies
from solar_mission_control.api.response_models import HttpResponse


def handle_metrics(deps: ApiDependencies) -> HttpResponse:
    body = deps.metrics.render_prometheus().encode("utf-8")
    return HttpResponse(status=200, body=body, content_type="text/plain; version=0.0.4; charset=utf-8")
