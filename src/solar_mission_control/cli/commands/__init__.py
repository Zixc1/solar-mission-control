"""CLI command implementations."""

from solar_mission_control.cli.commands.backup import run_backup
from solar_mission_control.cli.commands.health import run_health
from solar_mission_control.cli.commands.migrate import run_migrate
from solar_mission_control.cli.commands.quick import run_quick
from solar_mission_control.cli.commands.replay import run_replay
from solar_mission_control.cli.commands.report import run_report
from solar_mission_control.cli.commands.run import run_continuous
from solar_mission_control.cli.commands.serve import run_serve
from solar_mission_control.cli.commands.simulate import run_simulate
from solar_mission_control.cli.commands.verify import run_verify

__all__ = [
    "run_backup",
    "run_continuous",
    "run_health",
    "run_migrate",
    "run_quick",
    "run_replay",
    "run_report",
    "run_serve",
    "run_simulate",
    "run_verify",
]
