"""Geomagnetic Kp & Dst stacked diagnostic overview plot."""

from __future__ import annotations

from pathlib import Path
from typing import Optional, Sequence

from solar_mission_control.domain.telemetry import DstObservation, KpObservation
from solar_mission_control.visualization.figure_writer import save_figure
from solar_mission_control.visualization.styles import HAS_MATPLOTLIB, PALETTE, plt


def _style_axis(ax) -> None:
    ax.set_facecolor(PALETTE["panel"])
    ax.tick_params(colors=PALETTE["text"], labelsize=8)
    for spine in ax.spines.values():
        spine.set_color(PALETTE["grid"])
    ax.grid(True, linestyle="--", alpha=0.35, color=PALETTE["grid"])


def plot_geomagnetic(kp: Sequence[KpObservation], dst: Sequence[DstObservation], dest_path: Path) -> Optional[Path]:
    if not HAS_MATPLOTLIB or plt is None:
        return None
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9.0, 5.2), dpi=110, sharex=bool(kp and dst))
    fig.patch.set_facecolor(PALETTE["bg"])
    _style_axis(ax1)
    _style_axis(ax2)

    if kp:
        kp_sorted = sorted(kp, key=lambda k: k.timestamp)
        xs = [k.timestamp for k in kp_sorted]
        ys = [float(k.kp) for k in kp_sorted]
        colors = [
            PALETTE["alert"] if v >= 6.0 else ("#f97316" if v >= 5.0 else (PALETTE["secondary"] if v >= 4.0 else PALETTE["nominal"]))
            for v in ys
        ]
        ax1.bar(xs, ys, width=0.10, color=colors, alpha=0.9, label="Kp Index")
        ax1.axhline(5.0, color=PALETTE["alert"], linestyle="--", linewidth=1.0, alpha=0.8, label="G1 Storm (Kp=5)")
        ax1.set_ylim(0, 9.2)
        ax1.set_ylabel("Kp [0-9]", color=PALETTE["text"], fontsize=8)
        ax1.legend(loc="upper left", fontsize=8)
    else:
        ax1.text(0.5, 0.5, "Planetary Kp Unavailable", transform=ax1.transAxes, ha="center", color=PALETTE["text"])
    ax1.set_title("Geomagnetic Activity: Planetary Kp & Kyoto Dst", color=PALETTE["text"], fontsize=10)

    if dst:
        dst_sorted = sorted(dst, key=lambda d: d.timestamp)
        xs_d = [d.timestamp for d in dst_sorted]
        ys_d = [float(d.dst) for d in dst_sorted]
        ax2.plot(xs_d, ys_d, color=PALETTE["primary"], linewidth=1.5, label="Kyoto Dst [nT]")
        ax2.axhline(0.0, color=PALETTE["grid"], linestyle=":", linewidth=0.9)
        ax2.axhline(-50.0, color=PALETTE["secondary"], linestyle="--", linewidth=1.0, alpha=0.8, label="Moderate Storm (-50 nT)")
        ax2.set_ylabel("Dst [nT]", color=PALETTE["text"], fontsize=8)
        ax2.legend(loc="upper left", fontsize=8)
    else:
        ax2.text(0.5, 0.5, "Kyoto Dst Unavailable", transform=ax2.transAxes, ha="center", color=PALETTE["text"])

    return save_figure(fig, dest_path)
