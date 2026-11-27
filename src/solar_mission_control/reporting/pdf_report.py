"""PDF report generator rendered strictly from the single ReportSnapshot."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from solar_mission_control.domain.snapshots import ReportSnapshot
from solar_mission_control.reporting.text_report import render_text_report


def write_pdf_report(snapshot: ReportSnapshot | Dict[str, Any], dest_path: str | Path) -> Optional[Path]:
    """Write a formatted PDF summary via reportlab when available."""
    try:
        from reportlab.lib.pagesizes import letter  # type: ignore[import-not-found]
        from reportlab.pdfgen import canvas  # type: ignore[import-not-found]
    except ImportError:
        return None

    target = Path(dest_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    text = render_text_report(snapshot)

    c = canvas.Canvas(str(target), pagesize=letter)
    c.setFont("Courier", 8.5)
    _, height = letter
    y = height - 40
    for line in text.splitlines():
        if y < 40:
            c.showPage()
            c.setFont("Courier", 8.5)
            y = height - 40
        c.drawString(36, y, line[:105])
        y -= 11
    c.save()
    return target
