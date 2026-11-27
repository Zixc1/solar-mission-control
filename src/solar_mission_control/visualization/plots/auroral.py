"""Estimated equatorward auroral geomagnetic latitude boundary plot (v5.8)."""

from __future__ import annotations

from pathlib import Path
from typing import Optional, Sequence

from solar_mission_control.domain.forecasts import ExternalForecastPoint
from solar_mission_control.domain.telemetry import KpObservation
from solar_mission_control.processing.finite_numbers import is_finite_number
from solar_mission_control.processing.timestamps import parse_utc_timestamp
from solar_mission_control.science.auroral_screening import estimate_auroral_boundary
from solar_mission_control.visualization.figure_writer import save_figure
from solar_mission_control.visualization.styles import PALETTE, configure_figure, format_time_axis


def plot_auroral_boundary(
    kp_obs: Sequence[KpObservation],
    kp_forecasts: Sequence[ExternalForecastPoint],
    dest_path: Path,
) -> Optional[Path]:
    fig, ax = configure_figure((10.0, 4.3))
    if fig is None or ax is None:
        return None

    obs_pts = []
    for k in kp_obs:
        if is_finite_number(k.kp):
            lat = estimate_auroral_boundary(float(k.kp)).equatorward_geomag_lat_deg
            if lat is not None:
                obs_pts.append((k.timestamp, lat))
    obs_pts.sort(key=lambda item: item[0])

    fc_pts = []
    for pt in kp_forecasts:
        dt = parse_utc_timestamp(pt.target_start)
        if dt is not None and is_finite_number(pt.value):
            lat = estimate_auroral_boundary(float(pt.value)).equatorward_geomag_lat_deg
            if lat is not None:
                fc_pts.append((dt, lat))
    fc_pts.sort(key=lambda item: item[0])

    if obs_pts or fc_pts:
        if obs_pts:
            ax.plot([p[0] for p in obs_pts], [p[1] for p in obs_pts], "-", color=PALETTE["nominal"], lw=1.6, label="Observed boundary")
        if fc_pts:
            ax.plot([p[0] for p in fc_pts], [p[1] for p in fc_pts], "--", color=PALETTE["primary"], lw=1.6, label="Forecast boundary")
        ax.legend(loc="upper left", fontsize=8)
        format_time_axis(ax)
    else:
        ax.text(0.5, 0.5, "Auroral Boundary Unavailable (Kp Missing)", transform=ax.transAxes, ha="center", color=PALETTE["text"])

    ax.set_ylim(70, 40)
    ax.set_ylabel("Geomagnetic latitude [deg]", color=PALETTE["text"], fontsize=8)
    ax.set_xlabel("Time (UTC)", color=PALETTE["text"], fontsize=8)
    ax.set_title("Estimated Equatorward Auroral Boundary (Empirical Screening)", color=PALETTE["text"], fontsize=10, weight="bold")
    return save_figure(fig, dest_path)
