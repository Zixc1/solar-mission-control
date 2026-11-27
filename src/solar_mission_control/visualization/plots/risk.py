"""Risk timeline plot preserving gaps for unavailable hours and shaded severity bands."""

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

    # Severity background bands
    for lo, hi, color, lbl in (
        (0, 20, "#10b981", "Nominal (0-20)"),
        (20, 40, "#f59e0b", "Elevated (20-40)"),
        (40, 60, "#f97316", "Moderate (40-60)"),
        (60, 80, "#ef4444", "High (60-80)"),
        (80, 100, "#991b1b", "Severe (80-100)"),
    ):
        ax.axhspan(lo, hi, color=color, alpha=0.07)
        ax.text(0.99, (lo + hi) / 2.0, lbl, transform=ax.get_yaxis_transform(), ha="right", va="center", fontsize=7, color="#94a3b8", alpha=0.8)

    pts = [
        (parse_utc_timestamp(row.get("timestamp")), row.get("overall_risk"))
        for row in timeline
    ]
    valid_pts = [(t, float(v)) for t, v in pts if t is not None and is_finite_number(v)]
    if valid_pts:
        ax.plot(
            [p[0] for p in valid_pts],
            [p[1] for p in valid_pts],
            color=PALETTE["primary"],
            marker="o",
            markersize=3.5,
            linewidth=1.6,
            label="Composite Risk Score",
        )
        ax.set_ylim(0, 100)
        ax.set_ylabel("Risk Score [0-100]", color=PALETTE["text"], fontsize=8)
        ax.legend(loc="upper left", fontsize=8)
    else:
        ax.set_ylim(0, 100)
        ax.text(0.5, 0.5, "Risk Timeline Unavailable (Missing Required Feeds)", transform=ax.transAxes, ha="center", color=PALETTE["text"])
    ax.set_title("Operational Risk Timeline (Gaps = Unavailable Hours)", color=PALETTE["text"], fontsize=10)
    return save_figure(fig, dest_path)
