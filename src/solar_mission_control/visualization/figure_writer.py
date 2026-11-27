"""Safe matplotlib figure writer guaranteeing figure cleanup."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from solar_mission_control.visualization.styles import HAS_MATPLOTLIB, plt


def save_figure(fig: Any, dest_path: str | Path) -> Optional[Path]:
    if not HAS_MATPLOTLIB or fig is None:
        return None
    target = Path(dest_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        try:
            fig.tight_layout()
        except Exception:
            pass
        fig.savefig(str(target), dpi=135, facecolor=fig.get_facecolor())
        return target
    finally:
        plt.close(fig)
