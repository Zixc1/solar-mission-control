"""F10.7 cm solar radio flux plot."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional, Sequence

from solar_mission_control.processing.finite_numbers import is_finite_number
from solar_mission_control.visualization.figure_writer import save_figure
from solar_mission_control.visualization.styles import PALETTE, configure_figure


def plot_f107(records: Sequence[Dict[str, Any]], dest_path: Path) -> Optional[Path]:
    fig, ax = configure_figure()
    if fig is None or ax is None:
        return None
    vals = [float(r["flux"]) for r in records if is_finite_number(r.get("flux"))]
    if vals:
        ax.plot(range(len(vals)), vals, color=PALETTE["nominal"])
    else:
        ax.text(0.5, 0.5, "F10.7 Flux Unavailable", transform=ax.transAxes, ha="center", color=PALETTE["text"])
    ax.set_title("F10.7 cm Solar Radio Flux [sfu]", color=PALETTE["text"], fontsize=10)
    return save_figure(fig, dest_path)
