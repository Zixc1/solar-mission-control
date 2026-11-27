"""Five-panel L1 solar wind stack (Speed, Density, Log Temperature, Bt/Bz, Newell Coupling)."""

from __future__ import annotations

from pathlib import Path
from typing import Optional, Sequence

from solar_mission_control.domain.telemetry import SolarWindData
from solar_mission_control.processing.finite_numbers import is_finite_number
from solar_mission_control.science.coupling import newell_coupling
from solar_mission_control.visualization.figure_writer import save_figure
from solar_mission_control.visualization.styles import HAS_MATPLOTLIB, PALETTE, SCALE_COLORS, format_time_axis, plt, style_axis


def plot_solar_wind(records: Sequence[SolarWindData], dest_path: Path) -> Optional[Path]:
    if not HAS_MATPLOTLIB or plt is None:
        return None
    ordered = sorted(records, key=lambda r: r.timestamp)
    sp = [(r.timestamp, float(r.speed)) for r in ordered if is_finite_number(r.speed)]
    dn = [(r.timestamp, float(r.density)) for r in ordered if is_finite_number(r.density) and r.density >= 0]
    tp = [(r.timestamp, float(r.temperature)) for r in ordered if is_finite_number(r.temperature) and r.temperature > 0]
    bz = [(r.timestamp, float(r.bz)) for r in ordered if is_finite_number(r.bz)]
    bt = [(r.timestamp, float(r.bt)) for r in ordered if is_finite_number(r.bt)]
    nc = []
    for r in ordered:
        c = newell_coupling(r.speed, r.by if is_finite_number(r.by) else 0.0, r.bz)
        if is_finite_number(c):
            nc.append((r.timestamp, float(c)))  # type: ignore[arg-type]

    source = ordered[-1].source if ordered else "L1"
    fig, axes = plt.subplots(5, 1, figsize=(9.6, 10.6), dpi=135, sharex=True, gridspec_kw={"hspace": 0.14})
    fig.patch.set_facecolor(PALETTE["bg"])
    for ax in axes:
        style_axis(ax)

    # Panel 1: Speed
    if sp:
        axes[0].plot([p[0] for p in sp], [p[1] for p in sp], color=PALETTE["primary"], lw=1.2)
        vmax = max(p[1] for p in sp)
        for lvl, cidx, lbl in ((500.0, 1, "enhanced"), (600.0, 2, "high-speed"), (800.0, 4, "very high")):
            if lvl <= vmax * 1.15:
                axes[0].axhline(lvl, color=SCALE_COLORS[cidx], lw=0.8, ls="--", alpha=0.8)
                axes[0].text(0.985, lvl, lbl, transform=axes[0].get_yaxis_transform(), ha="right", va="bottom", fontsize=7, color=SCALE_COLORS[cidx])
    else:
        axes[0].text(0.5, 0.5, "L1 Plasma Speed Unavailable", transform=axes[0].transAxes, ha="center", color=PALETTE["text"])
    axes[0].set_ylabel("v [km/s]", color=PALETTE["text"], fontsize=8)
    axes[0].set_title(f"Solar Wind Stack at L1 ({source})", color=PALETTE["text"], fontsize=10, weight="bold")

    # Panel 2: Proton Density
    if dn:
        axes[1].plot([p[0] for p in dn], [p[1] for p in dn], color=PALETTE["nominal"], lw=1.0)
    else:
        axes[1].text(0.5, 0.5, "Proton Density Unavailable", transform=axes[1].transAxes, ha="center", color=PALETTE["muted"], fontsize=8)
    axes[1].set_ylabel("n_p [cm^-3]", color=PALETTE["text"], fontsize=8)

    # Panel 3: Proton Temperature (log)
    if tp:
        axes[2].semilogy([p[0] for p in tp], [p[1] for p in tp], color=PALETTE["tertiary"], lw=1.0)
    else:
        axes[2].text(0.5, 0.5, "Proton Temperature Unavailable", transform=axes[2].transAxes, ha="center", color=PALETTE["muted"], fontsize=8)
    axes[2].set_ylabel("T_p [K]", color=PALETTE["text"], fontsize=8)

    # Panel 4: IMF Bt & Bz
    if bt or bz:
        if bt:
            axes[3].plot([p[0] for p in bt], [p[1] for p in bt], color=PALETTE["muted"], lw=0.9, alpha=0.8, label="|B|")
        if bz:
            xs_bz = [p[0] for p in bz]
            ys_bz = [p[1] for p in bz]
            axes[3].plot(xs_bz, ys_bz, color=PALETTE["primary"], lw=1.15, label="Bz (GSM)")
            try:
                axes[3].fill_between(xs_bz, ys_bz, 0.0, where=[y < 0.0 for y in ys_bz], color=PALETTE["alert"], alpha=0.25, interpolate=True, label="Southward Bz")
            except Exception:
                pass
        axes[3].axhline(0.0, color=PALETTE["text"], lw=0.7, alpha=0.6)
        axes[3].legend(loc="upper left", ncol=3, fontsize=7.5)
    else:
        axes[3].text(0.5, 0.5, "L1 Magnetic Field Unavailable", transform=axes[3].transAxes, ha="center", color=PALETTE["muted"], fontsize=8)
    axes[3].set_ylabel("B [nT]", color=PALETTE["text"], fontsize=8)

    # Panel 5: Newell Coupling
    if nc:
        axes[4].plot([p[0] for p in nc], [p[1] for p in nc], color=PALETTE["secondary"], lw=1.05, label="dPhi_MP/dt")
        axes[4].axhline(4421.0, color=PALETTE["muted"], lw=0.85, ls="--")
        axes[4].text(0.985, 4421.0, "long-term avg (4421)", transform=axes[4].get_yaxis_transform(), ha="right", va="bottom", fontsize=7, color=PALETTE["muted"])
        axes[4].legend(loc="upper left", fontsize=7.5)
    else:
        axes[4].text(0.5, 0.5, "Newell Coupling Unavailable", transform=axes[4].transAxes, ha="center", color=PALETTE["muted"], fontsize=8)
    axes[4].set_ylabel("Newell Coupling", color=PALETTE["text"], fontsize=8)
    axes[4].set_xlabel("Time (UTC)", color=PALETTE["text"], fontsize=8)

    for ax in axes:
        format_time_axis(ax)

    return save_figure(fig, dest_path)
