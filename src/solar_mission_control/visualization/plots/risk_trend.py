"""24-hour operational risk trend plot with RISING/FALLING/STABLE indicator (v5.8)."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from typing import Any, Dict, Optional, Sequence

from solar_mission_control.processing.finite_numbers import is_finite_number
from solar_mission_control.processing.timestamps import parse_utc_timestamp
from solar_mission_control.visualization.figure_writer import save_figure
from solar_mission_control.visualization.styles import PALETTE, configure_figure, format_time_axis


def plot_risk_trend(
    timeline: Sequence[Dict[str, Any]],
    trend_info: Dict[str, Any],
    dest_path: Path,
) -> Optional[Path]:
    fig, ax = configure_figure((10.0, 4.3))
    if fig is None or ax is None:
        return None

    hist = [row for row in timeline if row.get("kind", "historical") == "historical"]
    parsed_pts = [(parse_utc_timestamp(r.get("timestamp")), r) for r in hist]
    parsed_pts = [(t, r) for t, r in parsed_pts if t is not None]
    if parsed_pts:
        last_t = max(t for t, _ in parsed_pts)
        cutoff = last_t - timedelta(hours=24)
        win = [(t, r) for t, r in parsed_pts if t >= cutoff]
    else:
        win = []

    if len(win) >= 2:
        specs = (
            ("composite", "Composite", PALETTE["text"], 2.0),
            ("xray", "X-ray", PALETTE["secondary"], 1.05),
            ("protons", "Protons", PALETTE["tertiary"], 1.05),
            ("geomagnetic", "Geomagnetic", PALETTE["nominal"], 1.05),
            ("solar_wind", "Solar wind", PALETTE["primary"], 1.05),
        )
        for key, label, color, lw in specs:
            xs = [t for t, _ in win]
            ys = [
                float(r["overall_risk"]) if (key == "composite" and is_finite_number(r.get("overall_risk")))
                else (float((r.get("components") or {}).get(key)) if is_finite_number((r.get("components") or {}).get(key)) else float("nan"))
                for _, r in win
            ]
            if any(is_finite_number(y) for y in ys):
                ax.plot(xs, ys, color=color, lw=lw, label=label)

        def _f(v: Any) -> str:
            return f"{float(v):.0f}" if is_finite_number(v) else "N/A"

        badge = (
            f"{trend_info.get('label', 'STABLE')} | "
            f"current {_f(trend_info.get('current'))} | "
            f"min {_f(trend_info.get('minimum'))} | "
            f"max {_f(trend_info.get('maximum'))}"
        )
        ax.text(0.99, 0.96, badge, transform=ax.transAxes, ha="right", va="top", fontsize=8.5, weight="bold", color=PALETTE["text"])
        ax.legend(loc="upper left", ncol=5, fontsize=7.5)
        format_time_axis(ax)
    else:
        ax.text(0.5, 0.5, "Insufficient 24h History for Risk Trend", transform=ax.transAxes, ha="center", color=PALETTE["text"])

    ax.set_ylim(0, 100)
    ax.set_ylabel("Risk [0-100]", color=PALETTE["text"], fontsize=8)
    ax.set_title("24-Hour Operational Risk Trend", color=PALETTE["text"], fontsize=10, weight="bold")
    return save_figure(fig, dest_path)
