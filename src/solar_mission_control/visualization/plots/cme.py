"""CME speeds, active regions, F10.7, and PSP science-context plots."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional, Sequence

from solar_mission_control.domain.solar_events import CME
from solar_mission_control.processing.finite_numbers import is_finite_number
from solar_mission_control.visualization.figure_writer import save_figure
from solar_mission_control.visualization.styles import PALETTE, configure_figure


def plot_cmes(cmes: Sequence[CME], dest_path: Path) -> Optional[Path]:
    fig, ax = configure_figure()
    if fig is None or ax is None:
        return None
    pts = [(c.start_time, c.speed_kms) for c in cmes if c.start_time and is_finite_number(c.speed_kms)]
    if pts:
        ax.scatter([p[0] for p in pts], [p[1] for p in pts], color=PALETTE["secondary"])
    else:
        ax.text(0.5, 0.5, "No CME Speed Measurements", transform=ax.transAxes, ha="center", color=PALETTE["text"])
    ax.set_title("DONKI CME Kinematics", color=PALETTE["text"], fontsize=10)
    return save_figure(fig, dest_path)
