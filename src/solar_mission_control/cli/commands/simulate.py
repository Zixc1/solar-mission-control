"""CLI `simulate` command."""

from __future__ import annotations

import argparse
import json

from solar_mission_control.config.models import AppConfig
from solar_mission_control.replay.scenarios import list_scenarios, run_scenario


def run_simulate(args: argparse.Namespace, config: AppConfig) -> int:
    if getattr(args, "list", False) or not args.scenario:
        print(json.dumps({"scenarios": list_scenarios()}, indent=2))
        return 0
    out = run_scenario(args.scenario, config=config)
    print(json.dumps(out, indent=2, sort_keys=True))
    return 0
