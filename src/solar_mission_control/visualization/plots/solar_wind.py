"""L1 solar wind speed & IMF Bz plot."""

from __future__ import annotations

from pathlib import Path
from typing import Optional, Sequence

from solar_mission_control.domain.telemetry import SolarWindData
from solar_mission_control.processing.finite_numbers import is_finite_number
from solar_mission_control.visualization.figure_writer import save_figure
from solar_mission_control.visualization.styles import PALETTE, configure_figure


def plot_solar_wind(records: Sequence[SolarWindData], dest_path: Path) -> Optional[Path]:
    fig, ax = configure_figure()
    if fig is None or ax is None:
        return None
    sp = [(r.timestamp, r.speed) for r in records if is_finite_number(r.speed)]
    bz = [(r.timestamp, r.bz) for r in records if is_finite_number(r.bz)]
    if sp:
        ax.plot([p[0] for p in sp], [p[1] for p in sp], color=PALETTE["primary"], label="Speed [km/s]")
        ax.legend(loc="upper left", fontsize=8)
    elif bz:
        ax.plot([p[0] for p in bz], [p[1] for p in bz], color=PALETTE["alert"], label="IMF Bz [nT]")
        ax.legend(loc="upper left", fontsize=8)
    else:
        ax.text(0.5, 0.5, "L1 Solar Wind Unavailable", transform=ax.transAxes, ha="center", color=PALETTE["text"])
    ax.set_title("L1 Solar Wind Telemetry", color=PALETTE["text"], fontsize=10)
    return save_figure(fig, dest_path)
