"""API routes package."""

from solar_mission_control.api.routes.alerts import handle_list_alerts, handle_list_dead_letters
from solar_mission_control.api.routes.events import handle_list_events
from solar_mission_control.api.routes.health import handle_health
from solar_mission_control.api.routes.incidents import handle_acknowledge_incident, handle_list_incidents
from solar_mission_control.api.routes.metrics import handle_metrics
from solar_mission_control.api.routes.nowcasts import handle_get_nowcast, handle_recompute_nowcast
from solar_mission_control.api.routes.readiness import handle_readiness
from solar_mission_control.api.routes.snapshots import handle_snapshot
from solar_mission_control.api.routes.telemetry import handle_telemetry
from solar_mission_control.api.routes.verification import handle_verification_html, handle_verification_json

__all__ = [
    "handle_acknowledge_incident",
    "handle_get_nowcast",
    "handle_health",
    "handle_list_alerts",
    "handle_list_dead_letters",
    "handle_list_events",
    "handle_list_incidents",
    "handle_metrics",
    "handle_readiness",
    "handle_recompute_nowcast",
    "handle_snapshot",
    "handle_telemetry",
    "handle_verification_html",
    "handle_verification_json",
]
