"""NOAA active regions plot: grouped 24h C/M/X flare probability bars (area fallback)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional, Sequence

from solar_mission_control.processing.finite_numbers import is_finite_number
from solar_mission_control.visualization.figure_writer import save_figure
from solar_mission_control.visualization.styles import PALETTE, SCALE_COLORS, configure_figure


def plot_active_regions(regions: Sequence[Dict[str, Any]], dest_path: Path) -> Optional[Path]:
    fig, ax = configure_figure((10.0, 4.6))
    if fig is None or ax is None:
        return None

    latest_by_region: Dict[str, Dict[str, Any]] = {}
    for r in regions:
        reg = r.get("region")
        if not reg:
            continue
        key = str(reg)
        prev = latest_by_region.get(key)
        if prev is None or str(r.get("observed_date") or "") >= str(prev.get("observed_date") or ""):
            latest_by_region[key] = r

    deduped = list(latest_by_region.values())
    has_probs = any(
        is_finite_number(r.get("m_flare_probability")) or is_finite_number(r.get("c_flare_probability"))
        for r in deduped
    )
    if deduped and has_probs:
        top = sorted(
            deduped,
            key=lambda r: (
                -(float(r["m_flare_probability"]) if is_finite_number(r.get("m_flare_probability")) else 0.0),
                -(float(r["x_flare_probability"]) if is_finite_number(r.get("x_flare_probability")) else 0.0),
                -(float(r["area"]) if is_finite_number(r.get("area")) else 0.0),
            ),
        )[:12]
        xpos = list(range(len(top)))
        w = 0.25
        c_vals = [float(r["c_flare_probability"]) if is_finite_number(r.get("c_flare_probability")) else 0.0 for r in top]
        m_vals = [float(r["m_flare_probability"]) if is_finite_number(r.get("m_flare_probability")) else 0.0 for r in top]
        x_vals = [float(r["x_flare_probability"]) if is_finite_number(r.get("x_flare_probability")) else 0.0 for r in top]
        ax.bar([x - w for x in xpos], c_vals, w, color=SCALE_COLORS[1], label="C-class 24h")
        ax.bar(xpos, m_vals, w, color=SCALE_COLORS[3], label="M-class 24h")
        ax.bar([x + w for x in xpos], x_vals, w, color=SCALE_COLORS[5], label="X-class 24h")
        ax.set_xticks(xpos)
        ax.set_xticklabels([f"AR {r['region']}\n{r.get('location') or ''}" for r in top], fontsize=7.5)
        ax.set_ylim(0, 105)
        ax.set_ylabel("24-hour Flare Probability [%]", color=PALETTE["text"], fontsize=8)
        ax.legend(loc="upper right", ncol=3, fontsize=8)
        ax.set_title("NOAA Active-Region 24h C / M / X Flare Probabilities", color=PALETTE["text"], fontsize=10, weight="bold")
    elif deduped:
        with_area = [r for r in deduped if is_finite_number(r.get("area"))]
        top = sorted(with_area, key=lambda r: float(r["area"]), reverse=True)[:10]
        if top:
            labels = [f"AR {r['region']}" for r in top]
            areas = [float(r["area"]) for r in top]
            bars = ax.bar(labels, areas, color=PALETTE["primary"], alpha=0.88)
            ax.set_ylabel("Sunspot Area [msh]", color=PALETTE["text"], fontsize=8)
            ax.tick_params(axis="x", rotation=25)
            for bar, area in zip(bars, areas):
                ax.text(bar.get_x() + bar.get_width() / 2.0, area, f"{int(area)}", ha="center", va="bottom", fontsize=7, color=PALETTE["text"])
        else:
            ax.text(0.5, 0.5, "Active Region Data Unavailable", transform=ax.transAxes, ha="center", color=PALETTE["text"])
        ax.set_title("Top NOAA Solar Active Regions (Area [msh])", color=PALETTE["text"], fontsize=10, weight="bold")
    else:
        ax.text(0.5, 0.5, "Active Region Data Unavailable", transform=ax.transAxes, ha="center", color=PALETTE["text"])
        ax.set_title("NOAA Active-Region Flare Probabilities", color=PALETTE["text"], fontsize=10, weight="bold")
    return save_figure(fig, dest_path)
