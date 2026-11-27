"""CME speeds plot accepting CME dataclass instances or serialized dicts."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Optional, Sequence, Tuple

from solar_mission_control.processing.finite_numbers import is_finite_number
from solar_mission_control.processing.timestamps import parse_utc_timestamp
from solar_mission_control.visualization.figure_writer import save_figure
from solar_mission_control.visualization.styles import PALETTE, configure_figure


def _extract_cme_point(item: Any) -> Optional[Tuple[datetime, float, bool]]:
    if isinstance(item, dict):
        st_raw = item.get("start_time")
        sp = item.get("speed_kms")
        earth = bool(item.get("is_earth_directed", False))
    else:
        st_raw = getattr(item, "start_time", None)
        sp = getattr(item, "speed_kms", None)
        earth = bool(getattr(item, "is_earth_directed", False))
    dt = st_raw if isinstance(st_raw, datetime) else parse_utc_timestamp(st_raw)
    if dt is None or not is_finite_number(sp):
        return None
    return dt, float(sp), earth


def plot_cmes(cmes: Sequence[Any], dest_path: Path) -> Optional[Path]:
    fig, ax = configure_figure()
    if fig is None or ax is None:
        return None

    pts = [p for p in (_extract_cme_point(c) for c in cmes) if p is not None]
    if pts:
        earth_pts = [p for p in pts if p[2]]
        other_pts = [p for p in pts if not p[2]]
        if other_pts:
            ax.scatter([p[0] for p in other_pts], [p[1] for p in other_pts], color=PALETTE["secondary"], s=42, alpha=0.85, label="Non-Earth-Directed CME")
        if earth_pts:
            ax.scatter([p[0] for p in earth_pts], [p[1] for p in earth_pts], color=PALETTE["alert"], s=70, marker="^", label="Earth-Directed CME")
        ax.axhline(500.0, color=PALETTE["grid"], linestyle="--", linewidth=0.9, label="500 km/s Reference")
        ax.set_ylabel("Speed [km/s]", color=PALETTE["text"], fontsize=8)
        ax.legend(loc="upper left", fontsize=8)
    else:
        ax.text(0.5, 0.5, "No CME Speed Measurements", transform=ax.transAxes, ha="center", color=PALETTE["text"])
    ax.set_title("DONKI CME Kinematics (Speed vs Observation Time)", color=PALETTE["text"], fontsize=10)
    return save_figure(fig, dest_path)
