"""GOES X-ray flux plot filtering strictly finite positive channels."""

from __future__ import annotations

from pathlib import Path
from typing import Optional, Sequence

from solar_mission_control.domain.telemetry import XRayData
from solar_mission_control.processing.finite_numbers import is_finite_number
from solar_mission_control.visualization.figure_writer import save_figure
from solar_mission_control.visualization.styles import PALETTE, configure_figure


def plot_xray(records: Sequence[XRayData], dest_path: Path) -> Optional[Path]:
    fig, ax = configure_figure()
    if fig is None or ax is None:
        return None
    long_pts = [(r.timestamp, r.flux_long) for r in records if is_finite_number(r.flux_long) and r.flux_long > 0]
    short_pts = [(r.timestamp, r.flux_short) for r in records if is_finite_number(r.flux_short) and r.flux_short > 0]
    if long_pts:
        ax.semilogy([p[0] for p in long_pts], [p[1] for p in long_pts], color=PALETTE["secondary"], label="Long (0.1-0.8 nm)")
    if short_pts:
        ax.semilogy([p[0] for p in short_pts], [p[1] for p in short_pts], color=PALETTE["primary"], alpha=0.8, label="Short (0.05-0.4 nm)")
    if not long_pts and not short_pts:
        ax.text(0.5, 0.5, "GOES X-Ray Flux Unavailable", transform=ax.transAxes, ha="center", color=PALETTE["text"])
    else:
        ax.legend(loc="upper left", fontsize=8)
    ax.set_title("GOES Solar X-Ray Flux [W/m^2]", color=PALETTE["text"], fontsize=10)
    return save_figure(fig, dest_path)
