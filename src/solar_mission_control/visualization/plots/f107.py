"""F10.7 cm solar radio flux plot with real UTC timestamps."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from solar_mission_control.processing.finite_numbers import is_finite_number
from solar_mission_control.processing.timestamps import parse_utc_timestamp
from solar_mission_control.visualization.figure_writer import save_figure
from solar_mission_control.visualization.styles import PALETTE, configure_figure


def plot_f107(records: Sequence[Dict[str, Any]], dest_path: Path) -> Optional[Path]:
    fig, ax = configure_figure()
    if fig is None or ax is None:
        return None

    timed: List[Tuple[Any, float]] = []
    untimed: List[float] = []
    for r in records:
        flux = r.get("flux")
        if not is_finite_number(flux):
            continue
        dt = parse_utc_timestamp(r.get("time_tag"))
        if dt is not None:
            timed.append((dt, float(flux)))
        else:
            untimed.append(float(flux))

    if timed:
        timed.sort(key=lambda item: item[0])
        ax.plot([p[0] for p in timed], [p[1] for p in timed], color=PALETTE["nominal"], marker="o", markersize=3, linewidth=1.4, label="F10.7 [sfu]")
        ax.set_ylabel("Flux [sfu]", color=PALETTE["text"], fontsize=8)
        ax.legend(loc="upper left", fontsize=8)
    elif untimed:
        ax.plot(range(len(untimed)), untimed, color=PALETTE["nominal"], linewidth=1.4, label="F10.7 [sfu]")
        ax.set_ylabel("Flux [sfu]", color=PALETTE["text"], fontsize=8)
        ax.legend(loc="upper left", fontsize=8)
    else:
        ax.text(0.5, 0.5, "F10.7 Flux Unavailable", transform=ax.transAxes, ha="center", color=PALETTE["text"])
    ax.set_title("F10.7 cm Solar Radio Flux [sfu]", color=PALETTE["text"], fontsize=10)
    return save_figure(fig, dest_path)
