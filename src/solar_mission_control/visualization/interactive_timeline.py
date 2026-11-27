"""Interactive multi-trace timeline generator preserving None gaps without zero-coercion."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Sequence


def write_interactive_timeline(timeline: Sequence[Dict[str, Any]], dest_path: str | Path) -> Path:
    target = Path(dest_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        import plotly.graph_objects as go  # type: ignore[import-not-found]

        hist = [row for row in timeline if row.get("kind", "historical") == "historical"]
        fc = [row for row in timeline if row.get("kind") == "forecast"]
        fig = go.Figure()

        traces = (
            ("composite", "Composite Risk", "#f8fafc", 2.8),
            ("xray", "X-Ray", "#f59e0b", 1.7),
            ("protons", "Protons", "#a78bfa", 1.7),
            ("geomagnetic", "Geomagnetic", "#10b981", 1.7),
            ("solar_wind", "Solar Wind", "#38bdf8", 1.7),
        )
        for key, name, color, width in traces:
            if hist:
                xs_h = [row.get("timestamp") for row in hist]
                ys_h = [row.get("overall_risk") if key == "composite" else (row.get("components") or {}).get(key) for row in hist]
                fig.add_trace(
                    go.Scatter(
                        x=xs_h,
                        y=ys_h,
                        mode="lines+markers",
                        name=name,
                        line=dict(color=color, width=width),
                        marker=dict(size=4),
                        connectgaps=False,
                    )
                )
            if fc:
                xs_f = [row.get("timestamp") for row in fc]
                ys_f = [row.get("overall_risk") if key == "composite" else (row.get("components") or {}).get(key) for row in fc]
                if any(v is not None for v in ys_f):
                    fig.add_trace(
                        go.Scatter(
                            x=xs_f,
                            y=ys_f,
                            mode="lines+markers",
                            name=f"{name} (Forecast)",
                            line=dict(color=color, width=width, dash="dash"),
                            marker=dict(size=4),
                            connectgaps=False,
                        )
                    )

        fig.update_layout(
            title="Interactive Historical & 48h Forecast Risk Timeline (Gaps = Unavailable Hours)",
            yaxis=dict(title="Risk [0-100]", range=[0, 100], gridcolor="#1e293b"),
            xaxis=dict(title="UTC Time", gridcolor="#1e293b"),
            template="plotly_dark",
            paper_bgcolor="#0b1120",
            plot_bgcolor="#111827",
            hovermode="x unified",
            margin=dict(l=55, r=25, t=50, b=45),
        )
        fig.write_html(str(target), include_plotlyjs="cdn")
        return target
    except Exception:
        data_json = json.dumps(list(timeline))
        html_doc = f"<!DOCTYPE html><html><body><h1>Risk Timeline</h1><pre>{data_json}</pre></body></html>"
        target.write_text(html_doc, encoding="utf-8")
        return target
