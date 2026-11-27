"""PSP science-context and SunPy context visualization (strictly non-operational)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional, Sequence

from solar_mission_control.visualization.figure_writer import save_figure
from solar_mission_control.visualization.styles import PALETTE, configure_figure


def plot_psp_context(psp_summary: Dict[str, Any], dest_path: Path) -> Optional[Path]:
    fig, ax = configure_figure()
    if fig is None or ax is None:
        return None
    ax.text(
        0.5,
        0.5,
        f"PSP Science Context (Non-Operational)\nDatasets: {len(psp_summary)}",
        transform=ax.transAxes,
        ha="center",
        va="center",
        color=PALETTE["text"],
    )
    ax.set_title("Parker Solar Probe Context", color=PALETTE["text"], fontsize=10)
    return save_figure(fig, dest_path)
