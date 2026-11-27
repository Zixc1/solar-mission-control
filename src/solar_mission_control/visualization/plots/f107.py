"""F10.7 cm solar radio flux plot supporting monthly solar-cycle + 13-month smooth and daily flux."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from solar_mission_control.processing.finite_numbers import is_finite_number
from solar_mission_control.processing.timestamps import parse_utc_timestamp
from solar_mission_control.visualization.figure_writer import save_figure
from solar_mission_control.visualization.styles import PALETTE, configure_figure, format_time_axis


def plot_f107(records: Sequence[Dict[str, Any]], dest_path: Path) -> Optional[Path]:
    fig, ax = configure_figure((10.0, 4.4))
    if fig is None or ax is None:
        return None

    timed: List[Tuple[Any, float, Optional[float]]] = []
    untimed: List[float] = []
    for r in records:
        flux = r.get("flux")
        if not is_finite_number(flux):
            continue
        tag = r.get("timestamp") or r.get("time_tag")
        dt = parse_utc_timestamp(f"{tag}-01" if isinstance(tag, str) and re.fullmatch(r"\d{4}-\d{2}", tag) else tag)
        sm = float(r["smoothed_13m"]) if is_finite_number(r.get("smoothed_13m")) else None
        if dt is not None:
            timed.append((dt, float(flux), sm))
        else:
            untimed.append(float(flux))

    if timed:
        timed.sort(key=lambda item: item[0])
        xs = [p[0] for p in timed]
        ys = [p[1] for p in timed]
        smooth = [(p[0], p[2]) for p in timed if p[2] is not None]
        if smooth:
            ax.plot(xs, ys, color=PALETTE["muted"], lw=0.85, alpha=0.85, label="Monthly F10.7 [sfu]")
            ax.plot([s[0] for s in smooth], [s[1] for s in smooth], color=PALETTE["primary"], lw=2.0, label="13-month smooth")
            ax.set_title("Solar-Cycle Context from Monthly F10.7 cm Radio Flux", color=PALETTE["text"], fontsize=10, weight="bold")
        else:
            ax.plot(xs, ys, color=PALETTE["nominal"], marker="o", markersize=3, lw=1.4, label="F10.7 [sfu]")
            ax.set_title("F10.7 cm Solar Radio Flux [sfu]", color=PALETTE["text"], fontsize=10, weight="bold")
        latest_x, latest_y, _ = timed[-1]
        ax.scatter([latest_x], [latest_y], s=55, color=PALETTE["secondary"], zorder=4, label=f"Current {latest_y:.1f} sfu")
        ax.set_ylabel("F10.7 [sfu]", color=PALETTE["text"], fontsize=8)
        ax.legend(loc="upper left", fontsize=8)
        format_time_axis(ax, mark_now=False)
    elif untimed:
        ax.plot(range(len(untimed)), untimed, color=PALETTE["nominal"], lw=1.4, label="F10.7 [sfu]")
        ax.set_ylabel("F10.7 [sfu]", color=PALETTE["text"], fontsize=8)
        ax.legend(loc="upper left", fontsize=8)
        ax.set_title("F10.7 cm Solar Radio Flux [sfu]", color=PALETTE["text"], fontsize=10, weight="bold")
    else:
        ax.text(0.5, 0.5, "F10.7 Flux Unavailable", transform=ax.transAxes, ha="center", color=PALETTE["text"])
        ax.set_title("F10.7 cm Solar Radio Flux [sfu]", color=PALETTE["text"], fontsize=10, weight="bold")
    return save_figure(fig, dest_path)
