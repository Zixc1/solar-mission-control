"""Verification JSON and escaped HTML dashboard routes."""

from __future__ import annotations

from solar_mission_control.api.dependencies import ApiDependencies
from solar_mission_control.api.response_models import HttpResponse, json_response
from solar_mission_control.core.clock import utcnow
from solar_mission_control.reporting.html_report import render_verification_html
from solar_mission_control.storage.observation_versions import ObservationVersionRepository
from solar_mission_control.verification.dst_verification import verify_dst_forecasts


def _compute_verification_summary(deps: ApiDependencies) -> dict:
    now = utcnow()
    forecasts = deps.forecast_repo.list_issuances(limit=500)
    from datetime import timedelta
    dst_obs = ObservationVersionRepository(deps.database).get_dst_as_known_at(
        now - timedelta(days=30), now, as_of=now, allow_legacy=False
    )
    obs_map = {
        d.timestamp.isoformat(): {
            "dst": d.dst,
            "first_seen_at": d.first_seen_at,
            "availability_status": d.availability_status,
        }
        for d in dst_obs
    }
    return verify_dst_forecasts(forecasts, obs_map, reference_time=now, truth_mode="as_known_then")


def handle_verification_json(deps: ApiDependencies) -> HttpResponse:
    return json_response(200, _compute_verification_summary(deps))


def handle_verification_html(deps: ApiDependencies) -> HttpResponse:
    html_doc = render_verification_html(_compute_verification_summary(deps))
    return HttpResponse(status=200, body=html_doc.encode("utf-8"), content_type="text/html; charset=utf-8")
