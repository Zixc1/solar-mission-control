"""CME population kinematics plot with half-angle sizing, 750 km/s shock line & ETAs."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional, Sequence, Tuple

from solar_mission_control.core.clock import utcnow
from solar_mission_control.processing.finite_numbers import is_finite_number
from solar_mission_control.processing.timestamps import parse_utc_timestamp
from solar_mission_control.science.cme_transit import dbm_transit_hours
from solar_mission_control.visualization.figure_writer import save_figure
from solar_mission_control.visualization.styles import PALETTE, SCALE_COLORS, configure_figure, format_time_axis


def _extract_cme_point(item: Any) -> Optional[Tuple[datetime, float, bool, float, Optional[datetime]]]:
    if isinstance(item, dict):
        st_raw = item.get("start_time")
        sp = item.get("speed_kms")
        earth = bool(item.get("is_earth_directed", False))
        ha = item.get("half_angle_deg")
        eta_raw = item.get("estimated_arrival")
    else:
        st_raw = getattr(item, "start_time", None)
        sp = getattr(item, "speed_kms", None)
        earth = bool(getattr(item, "is_earth_directed", False))
        ha = getattr(item, "half_angle_deg", None)
        eta_raw = getattr(item, "estimated_arrival", None)
    dt = st_raw if isinstance(st_raw, datetime) else parse_utc_timestamp(st_raw)
    if dt is None or not is_finite_number(sp) or float(sp) <= 0.0:
        return None
    half_angle = float(ha) if is_finite_number(ha) and float(ha) > 0 else 22.0
    size = max(30.0, min(420.0, (half_angle ** 1.6) / 2.0))
    eta = eta_raw if isinstance(eta_raw, datetime) else parse_utc_timestamp(eta_raw)
    return dt, float(sp), earth, size, eta


def plot_cmes(
    cmes: Sequence[Any],
    dest_path: Path,
    *,
    cme_arrivals: Sequence[Dict[str, Any]] = (),
) -> Optional[Path]:
    fig, ax = configure_figure((9.6, 4.4))
    if fig is None or ax is None:
        return None

    pts = [p for p in (_extract_cme_point(c) for c in cmes) if p is not None]
    if pts:
        other_pts = [p for p in pts if not p[2]]
        earth_pts = [p for p in pts if p[2]]
        if other_pts:
            ax.scatter(
                [p[0] for p in other_pts],
                [p[1] for p in other_pts],
                s=[p[3] for p in other_pts],
                facecolors="none",
                edgecolors=PALETTE["muted"],
                linewidths=1.1,
                label="Not Earth-directed CME",
            )
        if earth_pts:
            ax.scatter(
                [p[0] for p in earth_pts],
                [p[1] for p in earth_pts],
                s=[p[3] for p in earth_pts],
                c=SCALE_COLORS[3],
                alpha=0.65,
                edgecolors=SCALE_COLORS[4],
                linewidths=1.2,
                marker="^",
                label="Earth-directed CME",
            )

        ax.axhline(750.0, color=PALETTE["muted"], ls="--", lw=0.85)
        ax.text(0.985, 750.0, "shock-driving regime (750 km/s)", transform=ax.get_yaxis_transform(), ha="right", va="bottom", fontsize=7.5, color=PALETTE["muted"])

        now = utcnow()
        from datetime import timedelta
        for dt, sp, _, _, eta in earth_pts[:6]:
            eta_dt = eta or (dt + timedelta(hours=dbm_transit_hours(sp)))
            hrs = (eta_dt - now).total_seconds() / 3600.0
            lbl = f"ETA +{hrs:.0f}h" if hrs > 0 else f"arrived {abs(hrs):.0f}h ago"
            ax.annotate(lbl, xy=(dt, sp), xytext=(0, 12), textcoords="offset points", ha="center", fontsize=7.5, color=PALETTE["text"])

        lo, hi = ax.get_ylim()
        ax.set_ylim(lo, hi + max(100.0, (hi - lo) * 0.16))
        ax.set_ylabel("Plane-of-sky speed [km/s]", color=PALETTE["text"], fontsize=8)
        ax.set_xlabel("Launch time (UTC)", color=PALETTE["text"], fontsize=8)
        ax.legend(loc="upper left", markerscale=0.5, fontsize=8)
        format_time_axis(ax)
    else:
        ax.text(0.5, 0.5, "No CME Speed Measurements", transform=ax.transAxes, ha="center", color=PALETTE["text"])
    ax.set_title("CME Population Catalogued by DONKI (Size = Half-Angle)", color=PALETTE["text"], fontsize=10, weight="bold")
    return save_figure(fig, dest_path)
