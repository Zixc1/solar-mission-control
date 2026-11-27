"""Interactive timeline generator preserving None gaps without zero-coercion."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Sequence


def write_interactive_timeline(timeline: Sequence[Dict[str, Any]], dest_path: str | Path) -> Path:
    target = Path(dest_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        import plotly.graph_objects as go  # type: ignore[import-not-found]
        xs = [row.get("timestamp") for row in timeline]
        ys = [row.get("overall_risk") for row in timeline]
        fig = go.Figure(data=[go.Scatter(x=xs, y=ys, mode="lines+markers", name="Risk Score", connectgaps=False)])
        fig.update_layout(title="Operational Risk Timeline (Gaps = Missing Data)", yaxis=dict(range=[0, 100]))
        fig.write_html(str(target), include_plotlyjs="cdn")
        return target
    except Exception:
        data_json = json.dumps(list(timeline))
        html_doc = f"<!DOCTYPE html><html><body><h1>Risk Timeline</h1><pre>{data_json}</pre></body></html>"
        target.write_text(html_doc, encoding="utf-8")
        return target
