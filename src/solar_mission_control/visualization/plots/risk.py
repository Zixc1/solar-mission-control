"""Risk timeline plot preserving gaps for unavailable hours."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional, Sequence

from solar_mission_control.processing.finite_numbers import is_finite_number
from solar_mission_control.processing.timestamps import parse_utc_timestamp
from solar_mission_control.visualization.figure_writer import save_figure
from solar_mission_control.visualization.styles import PALETTE, configure_figure


def plot_risk_timeline(timeline: Sequence[Dict[str, Any]], dest_path: Path) -> Optional[Path]:
    fig, ax = configure_figure()
    if fig is None or ax is None:
        return None
    pts = [
        (parse_utc_timestamp(row.get("timestamp")), row.get("overall_risk"))
        for row in timeline
    ]
    pts = [(t, float(v)) for t, v in pts if t is not None and is_finite_number(v)]
    if pts:
        ax.plot([p[0] for p in pts], [p[1] for p in pts], color=PALETTE["secondary"], marker="o", markersize=3)
        ax.set_ylim(0, 100)
    else:
        ax.text(0.5, 0.5, "Risk Timeline Unavailable (Missing Required Feeds)", transform=ax.transAxes, ha="center", color=PALETTE["text"])
    ax.set_title("Operational Risk Timeline", color=PALETTE["text"], fontsize=10)
    return save_figure(fig, dest_path)
