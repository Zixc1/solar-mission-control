"""GOES integral proton flux plot filtering strictly finite positive channels."""

from __future__ import annotations

from pathlib import Path
from typing import Optional, Sequence

from solar_mission_control.domain.telemetry import ProtonData
from solar_mission_control.processing.finite_numbers import is_finite_number
from solar_mission_control.visualization.figure_writer import save_figure
from solar_mission_control.visualization.styles import PALETTE, configure_figure


def plot_protons(records: Sequence[ProtonData], dest_path: Path) -> Optional[Path]:
    fig, ax = configure_figure()
    if fig is None or ax is None:
        return None
    pts = [(r.timestamp, r.flux_10mev) for r in records if is_finite_number(r.flux_10mev) and r.flux_10mev > 0]
    if pts:
        ax.semilogy([p[0] for p in pts], [p[1] for p in pts], color=PALETTE["alert"], label=">=10 MeV [pfu]")
        ax.axhline(10.0, color=PALETTE["secondary"], linestyle="--", linewidth=0.9, label="S1 Threshold (10 pfu)")
        ax.legend(loc="upper left", fontsize=8)
    else:
        ax.text(0.5, 0.5, "GOES Proton Flux Unavailable", transform=ax.transAxes, ha="center", color=PALETTE["text"])
    ax.set_title("GOES Integral Proton Flux", color=PALETTE["text"], fontsize=10)
    return save_figure(fig, dest_path)
