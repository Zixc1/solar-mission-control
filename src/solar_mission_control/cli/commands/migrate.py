"""CLI `migrate` command."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from solar_mission_control.storage.database import Database
from solar_mission_control.storage.migration_runner import MigrationRunner


def run_migrate(args: argparse.Namespace) -> int:
    runner = MigrationRunner(Database(Path(args.db)))
    applied = runner.migrate()
    print(json.dumps({
        "newly_applied": applied,
        "schema_version": runner.get_schema_version(),
        "migrations": runner.applied_migrations(),
    }, indent=2))
    return 0
