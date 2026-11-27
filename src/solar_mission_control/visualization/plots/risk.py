"""Historical + 48h forecast risk timeline plot preserving None gaps and component traces."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional, Sequence

from solar_mission_control.core.clock import utcnow
from solar_mission_control.processing.finite_numbers import is_finite_number
from solar_mission_control.processing.timestamps import parse_utc_timestamp
from solar_mission_control.visualization.figure_writer import save_figure
from solar_mission_control.visualization.styles import PALETTE, configure_figure, format_time_axis


def plot_risk_timeline(timeline: Sequence[Dict[str, Any]], dest_path: Path) -> Optional[Path]:
    fig, ax = configure_figure((10.0, 4.6))
    if fig is None or ax is None:
        return None

    for lo, hi, color, lbl in (
        (0, 20, "#10b981", "Nominal (0-20)"),
        (20, 40, "#eab308", "Elevated (20-40)"),
        (40, 60, "#f97316", "Moderate (40-60)"),
        (60, 80, "#ef4444", "High (60-80)"),
        (80, 100, "#991b1b", "Severe (80-100)"),
    ):
        ax.axhspan(lo, hi, color=color, alpha=0.07)
        ax.text(0.99, (lo + hi) / 2.0, lbl, transform=ax.get_yaxis_transform(), ha="right", va="center", fontsize=7, color=PALETTE["muted"], alpha=0.8)

    hist = [row for row in timeline if row.get("kind", "historical") == "historical"]
    fc = [row for row in timeline if row.get("kind") == "forecast"]

    series_specs = (
        ("xray", "X-ray", PALETTE["secondary"], 1.1),
        ("protons", "Protons", PALETTE["tertiary"], 1.1),
        ("geomagnetic", "Geomagnetic", PALETTE["nominal"], 1.1),
        ("solar_wind", "Solar wind", PALETTE["primary"], 1.1),
        ("composite", "Composite", PALETTE["text"], 2.1),
    )

    any_plotted = False
    for key, label, color, lw in series_specs:
        xs_h, ys_h = [], []
        for row in hist:
            t = parse_utc_timestamp(row.get("timestamp"))
            if t is None:
                continue
            v = row.get("overall_risk") if key == "composite" else (row.get("components") or {}).get(key)
            xs_h.append(t)
            ys_h.append(float(v) if is_finite_number(v) else float("nan"))
        if any(is_finite_number(v) for v in ys_h):
            ax.plot(xs_h, ys_h, "-", color=color, lw=lw, label=label)
            any_plotted = True

        xs_f, ys_f = [], []
        for row in fc:
            t = parse_utc_timestamp(row.get("timestamp"))
            if t is None:
                continue
            v = row.get("overall_risk") if key == "composite" else (row.get("components") or {}).get(key)
            if is_finite_number(v):
                xs_f.append(t)
                ys_f.append(float(v))
        if xs_f:
            ax.plot(xs_f, ys_f, "--", color=color, lw=max(1.2, lw * 0.9))
            any_plotted = True

    if fc:
        fc_times = [parse_utc_timestamp(r.get("timestamp")) for r in fc]
        fc_valid = [t for t in fc_times if t is not None]
        if fc_valid:
            now_mark = utcnow()
            ax.axvspan(now_mark, max(fc_valid), color=PALETTE["grid"], alpha=0.22, label="Forecast horizon")

    ax.set_ylim(0, 100)
    ax.set_ylabel("Risk Score [0-100]", color=PALETTE["text"], fontsize=8)
    ax.set_xlabel("Time (UTC)", color=PALETTE["text"], fontsize=8)
    if any_plotted:
        ax.legend(loc="upper left", ncol=3, fontsize=7.5)
        format_time_axis(ax, mark_now=True)
    else:
        ax.text(0.5, 0.5, "Risk Timeline Unavailable (Missing Required Feeds)", transform=ax.transAxes, ha="center", color=PALETTE["text"])
    ax.set_title("Historical & 48h Forecast Risk Timeline (Gaps = Unavailable Hours)", color=PALETTE["text"], fontsize=10, weight="bold")
    return save_figure(fig, dest_path)
