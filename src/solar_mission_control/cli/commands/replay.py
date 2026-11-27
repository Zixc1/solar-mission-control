"""CLI `replay` command (--at or --run-id)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from solar_mission_control.config.models import AppConfig
from solar_mission_control.domain.enums import ReplayPolicy
from solar_mission_control.replay.engine import ReplayEngine


def run_replay(args: argparse.Namespace, config: AppConfig) -> int:
    db_path = Path(args.db) if args.db else (config.general.resolved_private_dir / "databases" / "telemetry.db")
    engine = ReplayEngine(config=config)
    policy = ReplayPolicy(args.policy)
    if args.run_id:
        res = engine.replay_run_id(db_path, args.run_id, policy=policy, allow_legacy=bool(args.allow_legacy))
    elif args.at:
        res = engine.replay_at(db_path, args.at, policy=policy, allow_legacy=bool(args.allow_legacy))
    else:
        raise SystemExit("replay requires either --at <ISO> or --run-id <RUN_ID>")
    print(json.dumps(res.to_dict(), indent=2, sort_keys=True))
    return 0
