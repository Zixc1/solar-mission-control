"""CME arrival-window screening timeline and speed-vs-modeled-transit plots (v5.8)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional, Sequence

from solar_mission_control.processing.finite_numbers import is_finite_number
from solar_mission_control.processing.timestamps import parse_utc_timestamp
from solar_mission_control.visualization.figure_writer import save_figure
from solar_mission_control.visualization.styles import HAS_MATPLOTLIB, PALETTE, SCALE_COLORS, configure_figure, format_time_axis, mdates, plt, style_axis


def plot_cme_arrival_windows(cme_arrivals: Sequence[Dict[str, Any]], dest_path: Path) -> Optional[Path]:
    """Two-panel Earth-directed CME launch & horizontal arrival-window screening plot."""
    if not HAS_MATPLOTLIB or plt is None or mdates is None:
        return None
    usable = []
    for item in cme_arrivals or ():
        st = parse_utc_timestamp(item.get("start_time"))
        eta = parse_utc_timestamp(item.get("eta_utc"))
        lo = parse_utc_timestamp(item.get("lower_utc"))
        hi = parse_utc_timestamp(item.get("upper_utc"))
        sp = item.get("speed_kms")
        if st and eta and lo and hi and is_finite_number(sp):
            usable.append((st, float(sp), eta, lo, hi, float(item.get("uncertainty_hours") or 10.0)))
    if not usable:
        return None

    usable = usable[:8]
    fig, (ax0, ax1) = plt.subplots(2, 1, figsize=(10.2, 6.4), dpi=135, gridspec_kw={"height_ratios": [1.1, 1.0], "hspace": 0.28})
    fig.patch.set_facecolor(PALETTE["bg"])
    style_axis(ax0)
    style_axis(ax1)

    ax0.scatter([u[0] for u in usable], [u[1] for u in usable], s=75, c=PALETTE["primary"], edgecolors="#f8fafc", linewidths=0.7)
    for idx, (st, sp, _, _, _, _) in enumerate(usable, 1):
        ax0.annotate(f"CME {idx}", (st, sp), xytext=(5, 6), textcoords="offset points", fontsize=8, color=PALETTE["text"])
    ax0.set_ylabel("Plane-of-sky speed [km/s]", color=PALETTE["text"], fontsize=8)
    ax0.set_title("Earth-Directed CME Launches & Screening Arrival Windows", color=PALETTE["text"], fontsize=10, weight="bold")
    format_time_axis(ax0, mark_now=False)

    ys = list(range(len(usable)))
    for y, (_, sp, eta, lo, hi, unc_h) in zip(ys, usable):
        width_days = max(0.05, (hi - lo).total_seconds() / 86400.0)
        ax1.barh(y, width_days, left=mdates.date2num(lo), height=0.48, color=SCALE_COLORS[3], alpha=0.35, edgecolor=SCALE_COLORS[3])
        ax1.plot(eta, y, "o", color=PALETTE["secondary"], ms=7)
        ax1.text(eta, y + 0.26, f"ETA {eta:%m-%d %H:%M} +/-{unc_h:.0f}h", fontsize=7.5, ha="center", color=PALETTE["text"])

    ax1.set_yticks(ys)
    ax1.set_yticklabels([f"CME {i + 1}: {u[1]:.0f} km/s" for i, u in enumerate(usable)], fontsize=8)
    ax1.set_ylim(-0.6, max(0.6, len(usable) - 0.3))
    ax1.xaxis_date()
    format_time_axis(ax1, mark_now=True)
    ax1.set_xlabel("UTC Time (Bands = configurable screening uncertainty)", color=PALETTE["text"], fontsize=8)
    return save_figure(fig, dest_path)


def plot_cme_speed_vs_transit(cme_arrivals: Sequence[Dict[str, Any]], dest_path: Path) -> Optional[Path]:
    """Scatter of CME POS speed vs modeled transit time with linear fit (when N >= 3)."""
    fig, ax = configure_figure((9.6, 4.6))
    if fig is None or ax is None:
        return None
    pts = [
        (float(item["speed_kms"]), float(item["transit_hours"]))
        for item in cme_arrivals or ()
        if is_finite_number(item.get("speed_kms")) and is_finite_number(item.get("transit_hours"))
    ]
    if not pts:
        plt.close(fig)
        return None

    speeds = [p[0] for p in pts]
    hours = [p[1] for p in pts]
    ax.scatter(speeds, hours, s=80, alpha=0.82, color=PALETTE["primary"], edgecolors="#f8fafc", linewidths=0.7, label="Modeled Earth-directed CMEs")

    if len(pts) >= 3:
        try:
            import numpy as np
            sx = np.asarray(speeds, dtype=float)
            sy = np.asarray(hours, dtype=float)
            if np.ptp(sx) > 0:
                coef = np.polyfit(sx, sy, 1)
                poly = np.poly1d(coef)
                xl = np.linspace(sx.min(), sx.max(), 80)
                pred = poly(sx)
                tot = float(np.sum((sy - sy.mean()) ** 2))
                res = float(np.sum((sy - pred) ** 2))
                r2 = 1.0 - res / tot if tot > 0 else float("nan")
                ax.plot(xl, poly(xl), "--", color=PALETTE["secondary"], lw=1.5, label=f"Linear fit (R2={r2:.2f})")
        except Exception:
            pass

    ax.set_xlabel("Plane-of-sky speed [km/s]", color=PALETTE["text"], fontsize=8)
    ax.set_ylabel("Modeled transit time to L1 [hours]", color=PALETTE["text"], fontsize=8)
    ax.set_title("CME Speed vs Modeled Transit Time (Screening Estimates)", color=PALETTE["text"], fontsize=10, weight="bold")
    ax.legend(loc="upper right", fontsize=8)
    return save_figure(fig, dest_path)
