"""Matplotlib figure styling using headless Agg backend."""

from __future__ import annotations

from datetime import timezone
from typing import Any

try:
    import matplotlib
    matplotlib.use("Agg", force=True)
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt
    HAS_MATPLOTLIB = True
except Exception:
    matplotlib = None  # type: ignore[assignment]
    mdates = None  # type: ignore[assignment]
    plt = None  # type: ignore[assignment]
    HAS_MATPLOTLIB = False

from solar_mission_control.core.clock import utcnow

PALETTE = {
    "bg": "#0b1120",
    "panel": "#111827",
    "text": "#e5e7eb",
    "muted": "#94a3b8",
    "grid": "#334155",
    "primary": "#38bdf8",
    "secondary": "#f59e0b",
    "tertiary": "#a78bfa",
    "alert": "#ef4444",
    "nominal": "#10b981",
}

# NOAA R/S/G scale 0..5 colors matching v5.8 severity semantics
SCALE_COLORS = ("#10b981", "#eab308", "#f59e0b", "#f97316", "#ef4444", "#b91c1c")


def style_axis(ax: Any) -> None:
    """Apply consistent dark-mode mission-control styling to a Matplotlib axis."""
    ax.set_facecolor(PALETTE["panel"])
    ax.tick_params(colors=PALETTE["text"], labelsize=8)
    for spine in ax.spines.values():
        spine.set_color(PALETTE["grid"])
    ax.grid(True, linestyle="--", alpha=0.35, color=PALETTE["grid"])


def format_time_axis(ax: Any, *, mark_now: bool = True) -> None:
    """Format a UTC datetime x-axis cleanly and optionally mark NOW."""
    if not HAS_MATPLOTLIB or mdates is None:
        return
    locator = mdates.AutoDateLocator(minticks=4, maxticks=9)
    ax.xaxis.set_major_locator(locator)
    ax.xaxis.set_major_formatter(mdates.ConciseDateFormatter(locator, tz=timezone.utc))
    if mark_now:
        ax.axvline(utcnow(), color=PALETTE["text"], lw=0.85, ls=(0, (4, 3)), alpha=0.45, zorder=1)


def configure_figure(figsize: tuple[float, float] = (9.6, 4.3)) -> tuple[Any, Any]:
    if not HAS_MATPLOTLIB or plt is None:
        return None, None
    fig, ax = plt.subplots(figsize=figsize, dpi=135)
    fig.patch.set_facecolor(PALETTE["bg"])
    style_axis(ax)
    return fig, ax
