"""GOES integral proton flux plot with >=10, >=50, >=100 MeV channels and S1-S5 thresholds."""

from __future__ import annotations

from pathlib import Path
from typing import Optional, Sequence

from solar_mission_control.domain.telemetry import ProtonData
from solar_mission_control.processing.finite_numbers import is_finite_number
from solar_mission_control.visualization.figure_writer import save_figure
from solar_mission_control.visualization.styles import PALETTE, SCALE_COLORS, configure_figure, format_time_axis


def plot_protons(records: Sequence[ProtonData], dest_path: Path) -> Optional[Path]:
    fig, ax = configure_figure((9.6, 4.3))
    if fig is None or ax is None:
        return None

    ordered = sorted(records, key=lambda r: r.timestamp)
    channels = (
        (">=10 MeV", "flux_10mev", PALETTE["primary"], 1.35),
        (">=50 MeV", "flux_50mev", PALETTE["secondary"], 1.05),
        (">=100 MeV", "flux_100mev", PALETTE["tertiary"], 1.05),
    )
    plotted = False
    for label, attr, color, lw in channels:
        pts = [(r.timestamp, float(getattr(r, attr))) for r in ordered if is_finite_number(getattr(r, attr)) and float(getattr(r, attr)) > 0]
        if pts:
            ax.semilogy([p[0] for p in pts], [p[1] for p in pts], color=color, lw=lw, label=f"{label} [pfu]")
            plotted = True

    for threshold, lvl in ((10.0, 1), (100.0, 2), (1000.0, 3), (10000.0, 4), (100000.0, 5)):
        ax.axhline(threshold, color=SCALE_COLORS[lvl], lw=0.8, ls="--", alpha=0.8)
        ax.text(0.985, threshold, f"S{lvl}", transform=ax.get_yaxis_transform(), ha="right", va="bottom", fontsize=7.5, color=SCALE_COLORS[lvl])

    ax.set_yscale("log")
    ax.set_ylim(1e-2, 1e6)
    ax.set_ylabel("Integral flux [pfu]", color=PALETTE["text"], fontsize=8)
    ax.set_xlabel("Time (UTC)", color=PALETTE["text"], fontsize=8)
    ax.set_title("GOES Energetic Proton Environment (>=10 / 50 / 100 MeV)", color=PALETTE["text"], fontsize=10, weight="bold")
    if plotted:
        ax.legend(loc="upper left", ncol=3, fontsize=8)
        format_time_axis(ax)
    else:
        ax.text(0.5, 0.5, "GOES Proton Flux Unavailable", transform=ax.transAxes, ha="center", color=PALETTE["text"])
    return save_figure(fig, dest_path)
