"""NOAA active region plot (deduplicated latest per region, top 10 by area)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional, Sequence

from solar_mission_control.processing.finite_numbers import is_finite_number
from solar_mission_control.visualization.figure_writer import save_figure
from solar_mission_control.visualization.styles import PALETTE, configure_figure


def plot_active_regions(regions: Sequence[Dict[str, Any]], dest_path: Path) -> Optional[Path]:
    fig, ax = configure_figure()
    if fig is None or ax is None:
        return None

    latest_by_region: Dict[str, Dict[str, Any]] = {}
    for r in regions:
        reg = r.get("region")
        area = r.get("area")
        if not reg or not is_finite_number(area):
            continue
        key = str(reg)
        prev = latest_by_region.get(key)
        if prev is None or str(r.get("observed_date") or "") >= str(prev.get("observed_date") or ""):
            latest_by_region[key] = r

    top = sorted(latest_by_region.values(), key=lambda r: float(r["area"]), reverse=True)[:10]
    if top:
        labels = [f"AR {r['region']}" for r in top]
        areas = [float(r["area"]) for r in top]
        bars = ax.bar(labels, areas, color=PALETTE["primary"], alpha=0.88)
        ax.set_ylabel("Sunspot Area [msh]", color=PALETTE["text"], fontsize=8)
        ax.tick_params(axis="x", rotation=25)
        for bar, area in zip(bars, areas):
            ax.text(bar.get_x() + bar.get_width() / 2.0, area, f"{int(area)}", ha="center", va="bottom", fontsize=7, color=PALETTE["text"])
    else:
        ax.text(0.5, 0.5, "Active Region Data Unavailable", transform=ax.transAxes, ha="center", color=PALETTE["text"])
    ax.set_title("Top NOAA Solar Active Regions (Area [msh])", color=PALETTE["text"], fontsize=10)
    return save_figure(fig, dest_path)
