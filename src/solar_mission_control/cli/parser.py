"""CLI argument parser with Google Colab / Jupyter argv filtering."""

from __future__ import annotations

import argparse
from typing import List, Optional, Sequence


def filter_notebook_argv(argv: Optional[Sequence[str]] = None) -> List[str]:
    """Strip IPython/Colab launcher arguments (e.g. -f kernel.json) cleanly."""
    if argv is None:
        import sys
        items = list(sys.argv[1:])
    else:
        items = list(argv)
    cleaned: List[str] = []
    skip_next = False
    for tok in items:
        if skip_next:
            skip_next = False
            continue
        if tok == "-f" or tok.startswith("--Session."):
            skip_next = (tok == "-f")
            continue
        cleaned.append(tok)
    return cleaned


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="smc",
        description="Solar Mission Control 6.2 — Reproducible Space Weather Operations",
    )
    parser.add_argument("--config", help="Path to TOML/JSON configuration file")
    parser.add_argument("--runtime-dir", help="Base runtime directory containing private/ and published/")
    parser.add_argument("--no-psp", action="store_true", help="Disable Parker Solar Probe science context")
    parser.add_argument("--no-lyra", action="store_true", help="Disable LYRA science context")

    sub = parser.add_subparsers(dest="command")

    # run
    p_run = sub.add_parser("run", help="Run continuous core + science monitoring cycles")
    p_run.add_argument("--interval", type=int, default=300, help="Core cycle interval seconds")
    p_run.add_argument("--science-interval", type=int, default=1800, help="Science context interval seconds")
    p_run.add_argument("--max-cycles", type=int, default=1, help="Number of cycles to execute (0 = infinite)")

    # quick
    p_quick = sub.add_parser("quick", help="Run a single fast operational check without slow science loaders")
    p_quick.add_argument("--json", action="store_true", help="Emit JSON output")

    # report
    p_rep = sub.add_parser("report", help="Generate full report artifacts from live acquisition")
    p_rep.add_argument("--dry-run-alerts", action="store_true", help="Evaluate alert rules without sending HTTP posts")

    # serve
    p_srv = sub.add_parser("serve", help="Start read-only HTTP API + dashboard + SSE server")
    p_srv.add_argument("--host", default=None, help="Bind host (non-loopback requires SMC_API_TOKEN)")
    p_srv.add_argument("--port", type=int, default=None, help="Bind port")
    p_srv.add_argument(
        "--with-worker",
        action="store_true",
        help="Run initial acquisition cycle and background updater loop alongside the HTTP server",
    )
    p_srv.add_argument("--interval", type=int, default=300, help="Worker core cycle interval seconds")
    p_srv.add_argument("--science-interval", type=int, default=1800, help="Worker science context interval seconds")

    # health
    p_hlth = sub.add_parser("health", help="Print offline capability & health status")
    p_hlth.add_argument("--json", action="store_true", help="Emit JSON output")

    # replay
    p_rpl = sub.add_parser("replay", help="Deterministic offline replay by timestamp or run ID")
    p_rpl.add_argument("--at", help="Target UTC ISO timestamp for as-known-then / revised-truth replay")
    p_rpl.add_argument("--run-id", help="Replay a recorded operational RUN_ID")
    p_rpl.add_argument("--db", help="Path to source SQLite telemetry database")
    p_rpl.add_argument(
        "--policy",
        choices=("as_known_then", "final_revised_truth"),
        default="as_known_then",
        help="Observation availability policy",
    )
    p_rpl.add_argument("--allow-legacy", action="store_true", help="Include UNKNOWN_LEGACY rows")

    # simulate
    p_sim = sub.add_parser("simulate", help="Run deterministic offline fault/outage scenarios")
    p_sim.add_argument("--scenario", help="Scenario ID or filename stem from scenarios/")
    p_sim.add_argument("--list", action="store_true", help="List available scenarios")

    # verify
    p_ver = sub.add_parser("verify", help="Verify archived forecasts against observations")
    p_ver.add_argument("--db", help="Path to telemetry SQLite database")
    p_ver.add_argument("--allow-legacy", action="store_true")

    # backup
    p_bkp = sub.add_parser("backup", help="Online SQLite backup and integrity verification")
    p_bkp.add_argument("--db", required=True, help="Source SQLite database path")
    p_bkp.add_argument("--dest", required=True, help="Backup destination file path")

    # migrate
    p_mig = sub.add_parser("migrate", help="Apply pending SQLite migrations idempotently")
    p_mig.add_argument("--db", required=True, help="SQLite database path")

    return parser
