"""CLI `run` command (background core + science interval scheduler)."""

from __future__ import annotations

import argparse
import asyncio

from solar_mission_control.config.models import AppConfig
from solar_mission_control.core.application import SolarMissionControlApp
from solar_mission_control.orchestration.scheduler import CycleScheduler


def run_continuous(args: argparse.Namespace, config: AppConfig) -> int:
    app = SolarMissionControlApp(config)
    try:
        sched = CycleScheduler(
            core_fn=lambda: app.run_cycle(include_science_context=False),
            science_fn=lambda: app.acquisition_cycle.run_science_context(),
            core_interval_seconds=args.interval,
            science_interval_seconds=args.science_interval,
        )
        max_c = None if args.max_cycles == 0 else args.max_cycles
        asyncio.run(sched.run_loop(max_cycles=max_c))
        return 0
    finally:
        app.close()
