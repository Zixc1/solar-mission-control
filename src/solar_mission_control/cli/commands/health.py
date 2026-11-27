"""CLI `health` command."""

from __future__ import annotations

import argparse
import json

from solar_mission_control.observability.health_checks import liveness_check


def run_health(args: argparse.Namespace) -> int:
    info = liveness_check()
    print(json.dumps(info, indent=2, sort_keys=True))
    return 0
