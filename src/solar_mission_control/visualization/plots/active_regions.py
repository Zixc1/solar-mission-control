"""NOAA active region plot."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional, Sequence

from solar_mission_control.visualization.figure_writer import save_figure
from solar_mission_control.visualization.styles import PALETTE, configure_figure


def plot_active_regions(regions: Sequence[Dict[str, Any]], dest_path: Path) -> Optional[Path]:
    fig, ax = configure_figure()
    if fig is None or ax is None:
        return None
    valid = [r for r in regions if r.get("region") and r.get("area") is not None]
    if valid:
        labels = [str(r["region"]) for r in valid[:10]]
        areas = [float(r["area"]) for r in valid[:10]]
        ax.bar(labels, areas, color=PALETTE["primary"])
    else:
        ax.text(0.5, 0.5, "Active Region Data Unavailable", transform=ax.transAxes, ha="center", color=PALETTE["text"])
    ax.set_title("Solar Active Regions (Area [msh])", color=PALETTE["text"], fontsize=10)
    return save_figure(fig, dest_path)
