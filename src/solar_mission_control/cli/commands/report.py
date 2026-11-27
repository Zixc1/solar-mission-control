"""CLI `report` command."""

from __future__ import annotations

import argparse

from solar_mission_control.config.models import AppConfig
from solar_mission_control.core.application import SolarMissionControlApp


def run_report(args: argparse.Namespace, config: AppConfig) -> int:
    app = SolarMissionControlApp(config)
    try:
        published, alerts = app.run_cycle(
            include_science_context=True,
            dry_run_alerts=bool(getattr(args, "dry_run_alerts", False)),
        )
        print(f"Published {published.publication_id} (hash={published.snapshot.content_hash[:12]}, active_incidents={len(alerts['active_incidents'])})")
        return 0
    finally:
        app.close()
