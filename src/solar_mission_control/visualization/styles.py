"""Matplotlib figure styling using headless Agg backend."""

from __future__ import annotations

try:
    import matplotlib
    matplotlib.use("Agg", force=True)
    import matplotlib.pyplot as plt
    HAS_MATPLOTLIB = True
except Exception:
    matplotlib = None  # type: ignore[assignment]
    plt = None  # type: ignore[assignment]
    HAS_MATPLOTLIB = False

PALETTE = {
    "bg": "#0b1120",
    "panel": "#111827",
    "text": "#e5e7eb",
    "grid": "#334155",
    "primary": "#38bdf8",
    "secondary": "#f59e0b",
    "alert": "#ef4444",
    "nominal": "#10b981",
}


def configure_figure(figsize: tuple[float, float] = (9.0, 3.8)) -> tuple[Any, Any]:
    if not HAS_MATPLOTLIB:
        return None, None
    fig, ax = plt.subplots(figsize=figsize, dpi=110)
    fig.patch.set_facecolor(PALETTE["bg"])
    ax.set_facecolor(PALETTE["panel"])
    ax.tick_params(colors=PALETTE["text"], labelsize=8)
    for spine in ax.spines.values():
        spine.set_color(PALETTE["grid"])
    ax.grid(True, linestyle="--", alpha=0.35, color=PALETTE["grid"])
    return fig, ax
