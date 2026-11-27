"""Geomagnetic Kp & Dst overview plot."""

from __future__ import annotations

from pathlib import Path
from typing import Optional, Sequence

from solar_mission_control.domain.telemetry import DstObservation, KpObservation
from solar_mission_control.visualization.figure_writer import save_figure
from solar_mission_control.visualization.styles import PALETTE, configure_figure


def plot_geomagnetic(kp: Sequence[KpObservation], dst: Sequence[DstObservation], dest_path: Path) -> Optional[Path]:
    fig, ax = configure_figure()
    if fig is None or ax is None:
        return None
    if dst:
        ax.plot([d.timestamp for d in dst], [d.dst for d in dst], color=PALETTE["primary"], label="Dst [nT]")
        ax.legend(loc="upper left", fontsize=8)
    elif kp:
        ax.bar([k.timestamp for k in kp], [k.kp for k in kp], width=0.08, color=PALETTE["secondary"], label="Kp Index")
        ax.legend(loc="upper left", fontsize=8)
    else:
        ax.text(0.5, 0.5, "Geomagnetic Indices Unavailable", transform=ax.transAxes, ha="center", color=PALETTE["text"])
    ax.set_title("Geomagnetic Activity", color=PALETTE["text"], fontsize=10)
    return save_figure(fig, dest_path)
