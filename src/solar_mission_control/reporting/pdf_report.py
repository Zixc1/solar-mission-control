"""Comprehensive multi-page PDF report generator rendered strictly from a single ReportSnapshot."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional, Sequence
from xml.sax.saxutils import escape as _xml_escape

from solar_mission_control.domain.snapshots import ReportSnapshot
from solar_mission_control.reporting.plate_registry import PlateRecord
from solar_mission_control.reporting.text_report import render_text_report


def _resolve_plate_path(plate: PlateRecord, base_dir: Optional[Path]) -> Optional[Path]:
    raw = str(plate.relative_path or "").strip()
    if not raw:
        return None
    direct = Path(raw)
    if direct.is_file():
        return direct
    if base_dir is not None:
        cleaned = raw.lstrip("/")
        # Handle "/releases/<pub_id>/figures/foo.png" as well as "figures/foo.png"
        for marker in ("figures/", "images/"):
            idx = cleaned.find(marker)
            if idx != -1:
                cand = base_dir / cleaned[idx:]
                if cand.is_file():
                    return cand
        cand2 = base_dir / cleaned
        if cand2.is_file():
            return cand2
    return None


def write_pdf_report(
    snapshot: ReportSnapshot | Dict[str, Any],
    dest_path: str | Path,
    *,
    plates: Sequence[PlateRecord] = (),
    base_dir: Optional[Path] = None,
) -> Optional[Path]:
    """Write a comprehensive multi-page PDF summary + diagnostic/imagery plates via ReportLab."""
    try:
        from reportlab.lib.pagesizes import A4  # type: ignore[import-not-found]
        from reportlab.lib.styles import getSampleStyleSheet  # type: ignore[import-not-found]
        from reportlab.lib.units import cm  # type: ignore[import-not-found]
        from reportlab.platypus import (  # type: ignore[import-not-found]
            Image as PDFImage,
            PageBreak,
            Paragraph,
            Preformatted,
            SimpleDocTemplate,
            Spacer,
        )
    except ImportError:
        return None

    target = Path(dest_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    snap_dict = snapshot.to_dict() if isinstance(snapshot, ReportSnapshot) else dict(snapshot)
    text = render_text_report(snap_dict, plates=plates)

    styles = getSampleStyleSheet()
    doc = SimpleDocTemplate(
        str(target),
        pagesize=A4,
        leftMargin=1.25 * cm,
        rightMargin=1.25 * cm,
        topMargin=1.2 * cm,
        bottomMargin=1.2 * cm,
    )

    try:
        body = Preformatted(text, styles["Code"], maxLineLength=98)
    except TypeError:
        body = Preformatted(text, styles["Code"])

    story = [
        Paragraph("Solar Mission Control 6.0 — Operational &amp; Science Report", styles["Title"]),
        Paragraph(
            f"Run ID: {_xml_escape(str(snap_dict.get('run_id') or 'N/A'))} | "
            f"Generated: {_xml_escape(str(snap_dict.get('generated_at') or 'N/A'))}",
            styles["Normal"],
        ),
        Paragraph("Author: Ahmed.A.E (ahmed.abdo@science.tanta.edu.eg)", styles["Normal"]),
        Spacer(1, 10),
        body,
    ]

    for idx, plate in enumerate(plates, 1):
        img_path = _resolve_plate_path(plate, base_dir)
        if img_path is None:
            continue
        pnum = plate.plate_number or idx
        try:
            story.extend([
                PageBreak(),
                Paragraph(f"Plate {pnum}: {_xml_escape(plate.title or plate.key)}", styles["Heading2"]),
                Paragraph(
                    f"Category: {_xml_escape(plate.category)} | "
                    f"Source: {_xml_escape(plate.source or 'Pipeline')} | "
                    f"Observed: {_xml_escape(plate.observation_time_utc or 'N/A')}",
                    styles["Normal"],
                ),
                Spacer(1, 8),
                PDFImage(str(img_path), width=17.0 * cm, height=11.0 * cm, kind="proportional"),
                Spacer(1, 6),
            ])
            if plate.caption:
                story.append(Paragraph(_xml_escape(plate.caption), styles["BodyText"]))
        except Exception as exc:
            story.append(Paragraph(f"[Image skipped: {_xml_escape(type(exc).__name__)}]", styles["Normal"]))

    doc.build(story)
    return target
