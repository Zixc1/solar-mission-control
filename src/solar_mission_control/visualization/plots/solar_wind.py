"""L1 solar wind speed & IMF Bz / |B| stacked diagnostic plot."""

from __future__ import annotations

from pathlib import Path
from typing import Optional, Sequence

from solar_mission_control.domain.telemetry import SolarWindData
from solar_mission_control.processing.finite_numbers import is_finite_number
from solar_mission_control.visualization.figure_writer import save_figure
from solar_mission_control.visualization.styles import HAS_MATPLOTLIB, PALETTE, plt


def _style_axis(ax) -> None:
    ax.set_facecolor(PALETTE["panel"])
    ax.tick_params(colors=PALETTE["text"], labelsize=8)
    for spine in ax.spines.values():
        spine.set_color(PALETTE["grid"])
    ax.grid(True, linestyle="--", alpha=0.35, color=PALETTE["grid"])


def plot_solar_wind(records: Sequence[SolarWindData], dest_path: Path) -> Optional[Path]:
    if not HAS_MATPLOTLIB or plt is None:
        return None
    ordered = sorted(records, key=lambda r: r.timestamp)
    sp = [(r.timestamp, float(r.speed)) for r in ordered if is_finite_number(r.speed)]
    bz = [(r.timestamp, float(r.bz)) for r in ordered if is_finite_number(r.bz)]
    bt = [(r.timestamp, float(r.bt)) for r in ordered if is_finite_number(r.bt)]

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9.0, 5.2), dpi=110, sharex=bool(sp and (bz or bt)))
    fig.patch.set_facecolor(PALETTE["bg"])
    _style_axis(ax1)
    _style_axis(ax2)

    if sp:
        ax1.plot([p[0] for p in sp], [p[1] for p in sp], color=PALETTE["primary"], linewidth=1.3, label="Solar Wind Speed [km/s]")
        ax1.axhline(500.0, color=PALETTE["secondary"], linestyle="--", linewidth=0.9, alpha=0.8, label="High-Speed Stream (500 km/s)")
        ax1.set_ylabel("Speed [km/s]", color=PALETTE["text"], fontsize=8)
        ax1.legend(loc="upper left", fontsize=8)
    else:
        ax1.text(0.5, 0.5, "L1 Plasma Speed Unavailable", transform=ax1.transAxes, ha="center", color=PALETTE["text"])
    ax1.set_title("L1 Solar Wind Telemetry (Speed & IMF Bz)", color=PALETTE["text"], fontsize=10)

    if bz or bt:
        if bt:
            ax2.plot([p[0] for p in bt], [p[1] for p in bt], color="#94a3b8", linewidth=1.0, alpha=0.75, label="IMF |B| [nT]")
        if bz:
            xs_bz = [p[0] for p in bz]
            ys_bz = [p[1] for p in bz]
            ax2.plot(xs_bz, ys_bz, color=PALETTE["secondary"], linewidth=1.2, label="IMF Bz GSM [nT]")
            ax2.fill_between(xs_bz, ys_bz, 0.0, where=[y < 0.0 for y in ys_bz], color=PALETTE["alert"], alpha=0.28, label="Southward Bz < 0")
        ax2.axhline(0.0, color=PALETTE["grid"], linestyle=":", linewidth=0.9)
        ax2.set_ylabel("IMF [nT]", color=PALETTE["text"], fontsize=8)
        ax2.legend(loc="upper left", fontsize=8)
    else:
        ax2.text(0.5, 0.5, "L1 Magnetic Field Unavailable", transform=ax2.transAxes, ha="center", color=PALETTE["text"])

    return save_figure(fig, dest_path)
