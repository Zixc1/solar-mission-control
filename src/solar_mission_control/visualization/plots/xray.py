"""GOES soft X-ray flux plot with shaded A-X flare bands, right-axis letters & peak annotation."""

from __future__ import annotations

from pathlib import Path
from typing import Optional, Sequence

from solar_mission_control.domain.telemetry import XRayData
from solar_mission_control.processing.finite_numbers import is_finite_number
from solar_mission_control.visualization.figure_writer import save_figure
from solar_mission_control.visualization.styles import PALETTE, SCALE_COLORS, configure_figure, format_time_axis


def _xray_class(flux: float) -> str:
    if flux >= 1e-4:
        return f"X{flux / 1e-4:.1f}"
    if flux >= 1e-5:
        return f"M{flux / 1e-5:.1f}"
    if flux >= 1e-6:
        return f"C{flux / 1e-6:.1f}"
    if flux >= 1e-7:
        return f"B{flux / 1e-7:.1f}"
    return f"A{flux / 1e-8:.1f}"


def plot_xray(records: Sequence[XRayData], dest_path: Path) -> Optional[Path]:
    fig, ax = configure_figure((9.6, 4.4))
    if fig is None or ax is None:
        return None

    ordered = sorted(records, key=lambda r: r.timestamp)
    long_pts = [(r.timestamp, float(r.flux_long)) for r in ordered if is_finite_number(r.flux_long) and r.flux_long > 0]
    short_pts = [(r.timestamp, float(r.flux_short)) for r in ordered if is_finite_number(r.flux_short) and r.flux_short > 0]

    bands = (
        (1e-8, 1e-7, 0, 0.05),
        (1e-7, 1e-6, 0, 0.06),
        (1e-6, 1e-5, 1, 0.08),
        (1e-5, 1e-4, 3, 0.12),
        (1e-4, 1e-2, 5, 0.16),
    )
    for lo, hi, sev, shade in bands:
        ax.axhspan(lo, hi, color=SCALE_COLORS[sev], alpha=shade, zorder=0)
        ax.axhline(lo, color=PALETTE["grid"], lw=0.6, alpha=0.7, zorder=0)

    if long_pts:
        ax.semilogy([p[0] for p in long_pts], [p[1] for p in long_pts], color=PALETTE["secondary"], lw=1.4, label="0.1-0.8 nm (long, class)")
        peak_dt, peak_val = max(long_pts, key=lambda p: p[1])
        ax.annotate(
            f"peak {_xray_class(peak_val)}",
            xy=(peak_dt, peak_val),
            xytext=(0, 14),
            textcoords="offset points",
            ha="center",
            fontsize=8,
            color=PALETTE["text"],
            arrowprops=dict(arrowstyle="-", lw=0.8, color=PALETTE["muted"]),
        )
    if short_pts:
        ax.semilogy([p[0] for p in short_pts], [p[1] for p in short_pts], color=PALETTE["primary"], lw=0.95, alpha=0.85, label="0.05-0.4 nm (short)")

    ax.set_yscale("log")
    ax.set_ylim(1e-9, 1e-3)
    ax.set_ylabel("X-ray irradiance [W/m^2]", color=PALETTE["text"], fontsize=8)
    ax.set_xlabel("Time (UTC)", color=PALETTE["text"], fontsize=8)
    ax.set_title("GOES Soft X-Ray Flux [W/m^2]", color=PALETTE["text"], fontsize=10, weight="bold")

    if long_pts or short_pts:
        ax.legend(loc="upper left", ncol=2, fontsize=8)
        format_time_axis(ax)
    else:
        ax.text(0.5, 0.5, "GOES X-Ray Flux Unavailable", transform=ax.transAxes, ha="center", color=PALETTE["text"])

    letters = ax.twinx()
    letters.set_yscale("log")
    letters.set_ylim(ax.get_ylim())
    letters.set_yticks([3.16e-9, 3.16e-8, 3.16e-7, 3.16e-6, 3.16e-5, 3.16e-4])
    letters.set_yticklabels(["", "A", "B", "C", "M", "X"])
    letters.tick_params(length=0, labelsize=9.5, colors=PALETTE["text"])
    letters.grid(False)
    for spine in letters.spines.values():
        spine.set_color(PALETTE["grid"])

    return save_figure(fig, dest_path)
