"""Geomagnetic observed + forecast Kp & Kyoto Dst storm-band stacked diagnostic plot."""

from __future__ import annotations

from pathlib import Path
from typing import Optional, Sequence

from solar_mission_control.domain.forecasts import ExternalForecastPoint
from solar_mission_control.domain.telemetry import DstObservation, KpObservation
from solar_mission_control.processing.finite_numbers import is_finite_number
from solar_mission_control.processing.timestamps import parse_utc_timestamp
from solar_mission_control.visualization.figure_writer import save_figure
from solar_mission_control.visualization.styles import HAS_MATPLOTLIB, PALETTE, SCALE_COLORS, format_time_axis, plt, style_axis


def _kp_color(val: float) -> str:
    if val >= 9.0:
        return SCALE_COLORS[5]
    if val >= 8.0:
        return SCALE_COLORS[4]
    if val >= 7.0:
        return SCALE_COLORS[3]
    if val >= 6.0:
        return SCALE_COLORS[2]
    if val >= 5.0:
        return SCALE_COLORS[1]
    return SCALE_COLORS[0]


def plot_geomagnetic(
    kp: Sequence[KpObservation],
    dst: Sequence[DstObservation],
    dest_path: Path,
    *,
    kp_forecasts: Sequence[ExternalForecastPoint] = (),
) -> Optional[Path]:
    if not HAS_MATPLOTLIB or plt is None:
        return None
    from matplotlib.patches import Patch

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9.6, 5.8), dpi=135, sharex=bool((kp or kp_forecasts) and dst), gridspec_kw={"hspace": 0.18, "height_ratios": [1.15, 1.0]})
    fig.patch.set_facecolor(PALETTE["bg"])
    style_axis(ax1)
    style_axis(ax2)

    bar_w = 3.0 / 24.0
    if kp:
        kp_sorted = sorted(kp, key=lambda k: k.timestamp)
        xs = [k.timestamp for k in kp_sorted]
        ys = [float(k.kp) for k in kp_sorted]
        ax1.bar(xs, ys, width=bar_w, align="edge", color=[_kp_color(v) for v in ys], edgecolor=PALETTE["bg"], lw=0.4)

    if kp_forecasts:
        fc_pts = []
        for pt in kp_forecasts:
            dt = parse_utc_timestamp(pt.target_start)
            if dt is not None and is_finite_number(pt.value):
                fc_pts.append((dt, float(pt.value)))
        fc_pts.sort(key=lambda item: item[0])
        if fc_pts:
            ax1.bar(
                [p[0] for p in fc_pts],
                [p[1] for p in fc_pts],
                width=bar_w,
                align="edge",
                color=[_kp_color(p[1]) for p in fc_pts],
                alpha=0.45,
                hatch="///",
                edgecolor=PALETTE["bg"],
                lw=0.4,
            )

    if kp or kp_forecasts:
        ax1.axhline(5.0, color=SCALE_COLORS[1], lw=0.95, ls="--")
        ax1.text(0.985, 5.0, "G1 storm (Kp=5)", transform=ax1.get_yaxis_transform(), ha="right", va="bottom", fontsize=7.5, color=SCALE_COLORS[1])
        ax1.set_ylim(0, 9.2)
        ax1.set_yticks(range(0, 10))
        ax1.set_ylabel("Kp [0-9]", color=PALETTE["text"], fontsize=8)
        handles = [Patch(facecolor=SCALE_COLORS[0], label="Observed Kp")]
        if kp_forecasts:
            handles.append(Patch(facecolor=SCALE_COLORS[0], alpha=0.45, hatch="///", label="SWPC Forecast Kp"))
        ax1.legend(handles=handles, loc="upper left", ncol=2, fontsize=8)
        format_time_axis(ax1)
    else:
        ax1.text(0.5, 0.5, "Planetary Kp Unavailable", transform=ax1.transAxes, ha="center", color=PALETTE["text"])
    ax1.set_title("Geomagnetic Activity: Observed & Forecast Kp + Kyoto Dst", color=PALETTE["text"], fontsize=10, weight="bold")

    if dst:
        dst_sorted = sorted(dst, key=lambda d: d.timestamp)
        xs_d = [d.timestamp for d in dst_sorted]
        ys_d = [float(d.dst) for d in dst_sorted]
        ax2.plot(xs_d, ys_d, color=PALETTE["primary"], lw=1.4, label="Kyoto Dst [nT]")
        try:
            ax2.fill_between(xs_d, ys_d, 0.0, where=[v < 0.0 for v in ys_d], color=PALETTE["primary"], alpha=0.16, interpolate=True)
        except Exception:
            pass
        for lvl, cidx, lbl in ((-30.0, 1, "weak storm"), (-50.0, 2, "moderate"), (-100.0, 3, "intense"), (-250.0, 5, "super storm")):
            ax2.axhline(lvl, color=SCALE_COLORS[cidx], lw=0.75, ls="--", alpha=0.8)
            ax2.text(0.985, lvl, lbl, transform=ax2.get_yaxis_transform(), ha="right", va="bottom", fontsize=7, color=SCALE_COLORS[cidx])
        ax2.axhline(0.0, color=PALETTE["text"], lw=0.75, alpha=0.6)
        ax2.set_ylabel("Dst [nT]", color=PALETTE["text"], fontsize=8)
        ax2.set_xlabel("Time (UTC)", color=PALETTE["text"], fontsize=8)
        ax2.legend(loc="upper left", fontsize=8)
        format_time_axis(ax2)
    else:
        ax2.text(0.5, 0.5, "Kyoto Dst Unavailable", transform=ax2.transAxes, ha="center", color=PALETTE["text"])

    return save_figure(fig, dest_path)
