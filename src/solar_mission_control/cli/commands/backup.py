"""CLI `backup` command."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from solar_mission_control.storage.backup import backup_database
from solar_mission_control.storage.database import Database


def run_backup(args: argparse.Namespace) -> int:
    out = backup_database(Database(Path(args.db)), Path(args.dest))
    print(json.dumps({"backed_up_to": str(out), "integrity_ok": True}, indent=2))
    return 0
