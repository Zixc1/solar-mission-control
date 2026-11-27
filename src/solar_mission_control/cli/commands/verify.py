"""CLI `verify` command."""

from __future__ import annotations

import argparse
import json
from datetime import timedelta
from pathlib import Path

from solar_mission_control.config.models import AppConfig
from solar_mission_control.core.clock import utcnow
from solar_mission_control.storage.database import Database
from solar_mission_control.storage.forecast_repository import ForecastRepository
from solar_mission_control.storage.migration_runner import MigrationRunner
from solar_mission_control.storage.observation_versions import ObservationVersionRepository
from solar_mission_control.verification.dst_verification import verify_dst_forecasts


def run_verify(args: argparse.Namespace, config: AppConfig) -> int:
    db_path = Path(args.db) if args.db else (config.general.resolved_private_dir / "databases" / "telemetry.db")
    db = Database(db_path)
    MigrationRunner(db).migrate()
    now = utcnow()
    forecasts = ForecastRepository(db).list_issuances(limit=1000)
    dst_rows = ObservationVersionRepository(db).get_dst_as_known_at(
        now - timedelta(days=90), now, as_of=now, allow_legacy=bool(args.allow_legacy)
    )
    obs_map = {
        d.timestamp.isoformat(): {
            "dst": d.dst,
            "first_seen_at": d.first_seen_at,
            "availability_status": d.availability_status,
        }
        for d in dst_rows
    }
    summary = verify_dst_forecasts(forecasts, obs_map, reference_time=now, allow_legacy=bool(args.allow_legacy))
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0
