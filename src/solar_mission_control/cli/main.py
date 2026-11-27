"""Main CLI dispatcher."""

from __future__ import annotations

from typing import Any, Dict, Optional, Sequence

from solar_mission_control.cli.commands import (
    run_backup,
    run_continuous,
    run_health,
    run_migrate,
    run_quick,
    run_replay,
    run_report,
    run_serve,
    run_simulate,
    run_verify,
)
from solar_mission_control.cli.parser import build_parser, filter_notebook_argv
from solar_mission_control.config.loader import load_config


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(filter_notebook_argv(argv))

    overrides: Dict[str, Any] = {}
    if getattr(args, "runtime_dir", None):
        overrides.setdefault("general", {})["runtime_dir"] = args.runtime_dir
    if getattr(args, "no_psp", False):
        overrides.setdefault("acquisition", {})["enable_psp"] = False
    if getattr(args, "no_lyra", False):
        overrides.setdefault("acquisition", {})["enable_lyra"] = False

    cmd = args.command or "health"
    if cmd == "health":
        return run_health(args)
    if cmd == "backup":
        return run_backup(args)
    if cmd == "migrate":
        return run_migrate(args)

    cfg = load_config(config_path=getattr(args, "config", None), cli_overrides=overrides)
    if cmd == "run":
        return run_continuous(args, cfg)
    if cmd == "quick":
        return run_quick(args, cfg)
    if cmd == "report":
        return run_report(args, cfg)
    if cmd == "serve":
        return run_serve(args, cfg)
    if cmd == "replay":
        return run_replay(args, cfg)
    if cmd == "simulate":
        return run_simulate(args, cfg)
    if cmd == "verify":
        return run_verify(args, cfg)
    parser.print_help()
    return 1
