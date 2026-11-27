"""CLI `quick` command."""

from __future__ import annotations

import argparse
import json

from solar_mission_control.config.models import AppConfig
from solar_mission_control.core.application import SolarMissionControlApp
from solar_mission_control.reporting.text_report import render_text_report


def run_quick(args: argparse.Namespace, config: AppConfig) -> int:
    app = SolarMissionControlApp(config)
    try:
        published, _ = app.run_cycle(include_science_context=False)
        if getattr(args, "json", False):
            print(json.dumps(published.snapshot.to_dict(), indent=2, sort_keys=True))
        else:
            print(render_text_report(published.snapshot))
        return 0
    finally:
        app.close()
