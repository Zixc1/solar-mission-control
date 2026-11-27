"""HTML dashboard & verification renderer using assets/templates/ with strict escaping."""

from __future__ import annotations

import html
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from solar_mission_control.domain.incidents import AlertIncident
from solar_mission_control.domain.snapshots import ReportSnapshot, unfreeze_value
from solar_mission_control.reporting.formatting import format_number
from solar_mission_control.reporting.plate_registry import PlateRecord
from solar_mission_control.reporting.sections import (
    build_conditions_section,
    build_diagnostics_section,
    build_executive_section,
    build_forecast_section,
    build_quality_section,
)


def _load_template(rel_path: str) -> str:
    here = Path(__file__).resolve().parent.parent / "assets" / "templates" / rel_path
    if here.is_file():
        return here.read_text(encoding="utf-8")
    return ""


def _esc(val: Any) -> str:
    return html.escape("" if val is None else str(val), quote=True)


def render_html_dashboard(
    snapshot: ReportSnapshot | Dict[str, Any],
    *,
    plates: Sequence[PlateRecord] = (),
    incidents: Sequence[AlertIncident] = (),
    asset_prefix: str = "/",
    static_mode: bool = False,
    report_download_endpoint: Optional[str] = None,
    report_download_file: str = "solar_mission_control_report.pdf",
) -> str:
    """Render HTML operational dashboard directly from one immutable ReportSnapshot."""
    snap = snapshot.to_dict() if isinstance(snapshot, ReportSnapshot) else unfreeze_value(snapshot)
    exec_sec = build_executive_section(snap)
    conds = build_conditions_section(snap)
    fc = build_forecast_section(snap)
    qual = build_quality_section(snap)
    diag = build_diagnostics_section(snap)

    card_tpl = _load_template("components/condition_card.html")
    prov_tpl = _load_template("components/provenance_panel.html")
    banner_tpl = _load_template("components/quality_banner.html")
    inc_tpl = _load_template("components/incident_card.html")
    dash_tpl = _load_template("dashboard.html")

    condition_cards_html = "\n".join(
        card_tpl.format(
            key=_esc(c["key"]),
            title=_esc(c["title"]),
            status_class=_esc(c["status_class"]),
            status_label=_esc(c["status_label"]),
            display_value=_esc(c["display_value"]),
            units=_esc(c["units"]),
            source=_esc(c["source"]),
            observation_time=_esc(c["observation_time"]),
            retrieved_at=_esc(c["retrieved_at"]),
            age=_esc(c["age"]),
            coordinate_frame=_esc(c["coordinate_frame"]),
            quality_flags=_esc(c["quality_flags"]),
        )
        for c in conds
    )

    assessment_status = str(exec_sec["assessment_status"])
    provenance_html = prov_tpl.format(
        l1_source=_esc(qual["l1_source"]),
        l1_reason=_esc(qual["l1_reason"]),
        required_ready=_esc("YES" if qual["required_ready"] else "NO"),
        assessment_class=_esc("valid" if assessment_status == "AVAILABLE" else ("stale" if assessment_status == "PARTIAL" else "unavailable")),
        assessment_status=_esc(assessment_status),
        donki_status=_esc(qual["donki_status"]),
        missing_summary=_esc(qual["missing_summary"]),
        config_hash=_esc(qual["config_hash"]),
    )

    banner_cls = "valid" if qual["overall_status"] == "VALID" else ("stale" if qual["overall_status"] == "DEGRADED" else "unavailable")
    banner_msg = (
        "All required operational telemetry feeds are valid and fresh."
        if qual["required_ready"]
        else f"Required inputs missing, stale, or invalid ({qual['missing_summary']}). Assessment marked Unavailable."
    )
    banner_html = banner_tpl.format(
        banner_class=_esc(banner_cls),
        overall_status=_esc(qual["overall_status"]),
        banner_message=_esc(banner_msg),
    )

    fc_items = []
    if fc["outlook_available"]:
        fc_items.append(
            f"<div class='card status-nominal'><h3>SWPC Forecast Outlook</h3>"
            f"<p>Level: <strong>{_esc(fc['outlook_level'])}</strong> | Peak Kp: <strong>{_esc(fc['peak_kp_display'])}</strong></p>"
            f"<p>M-Flare: {_esc(fc['m_flare_prob_display'])} | X-Flare: {_esc(fc['x_flare_prob_display'])}</p></div>"
        )
    else:
        fc_items.append(
            "<div class='card status-unavailable'><h3>SWPC Forecast Outlook</h3>"
            "<span class='badge'>Unavailable</span><p>Forecast outlook unavailable (not coerced to 0%).</p></div>"
        )

    if fc["nowcast_available"]:
        rows = "".join(
            f"<li>+{_esc(h)}: Dst <strong>{_esc(format_number(p.get('dst_nt'), '.1f'))} nT</strong> "
            f"(Spread diagnostic: {_esc(format_number(p.get('ensemble_mean_minus_std_nt'), '.1f'))} to {_esc(format_number(p.get('ensemble_mean_plus_std_nt'), '.1f'))} nT)</li>"
            for h, p in sorted(fc["nowcast_predictions"].items())
        )
        fc_items.append(
            f"<div class='card status-valid'><h3>Operational Dst Nowcast Ensemble</h3>"
            f"<p>Issued: {_esc(fc['nowcast_issued_at'])} | L1: {_esc(fc['nowcast_selected_l1'])}</p>"
            f"<ul>{rows}</ul><small>Spread interpretation: {_esc(fc['spread_interpretation'])}</small></div>"
        )
    else:
        fc_items.append(
            "<div class='card status-unavailable'><h3>Operational Dst Nowcast</h3>"
            "<span class='badge'>Insufficient evidence</span><p>Insufficient aligned archive for nowcast.</p></div>"
        )

    mp = diag["magnetopause"]
    aur = diag["auroral"]
    diag_html = (
        f"<div class='card'><h3>Magnetopause Standoff (Shue 1998)</h3>"
        f"<p>{_esc(format_number(mp.get('standoff_re'), '.2f'))} R_E</p></div>"
        f"<div class='card'><h3>Auroral Equatorward Screening</h3>"
        f"<p>{_esc(format_number(aur.get('equatorward_geomag_lat_deg'), '.1f'))} deg ({_esc(aur.get('visibility_band', 'UNAVAILABLE'))})</p></div>"
    )

    if incidents:
        incident_cards_html = "\n".join(
            inc_tpl.format(
                severity_class=_esc((inc.scientific_severity or inc.data_quality_severity or "unavailable").lower()),
                incident_id=_esc(inc.incident_id),
                title=_esc(inc.title),
                status=_esc(inc.status),
                summary=_esc(inc.summary),
                kind=_esc(inc.kind),
                scientific_severity=_esc(inc.scientific_severity or "N/A"),
                data_quality_severity=_esc(inc.data_quality_severity),
                selected_source=_esc(inc.selected_source or "N/A"),
            )
            for inc in incidents
        )
    else:
        incident_cards_html = "<p class='muted'>No active operational alert incidents.</p>"

    plates_html = (
        "\n".join(
            f"<figure class='card'><figcaption><strong>{_esc(p.title)}</strong> "
            f"(Obs: {_esc(p.observation_time_utc or 'N/A')})</figcaption>"
            f"<img src='{_esc(p.relative_path)}' alt='{_esc(p.title)}' loading='lazy'></figure>"
            for p in plates
        )
        if plates
        else "<p class='muted'>No figures generated for this cycle.</p>"
    )

    risk_level = str(exec_sec["level"])
    risk_class = "unavailable" if risk_level == "UNAVAILABLE" else risk_level.lower()
    concerns_str = "; ".join(exec_sec["concerns"]) if exec_sec["concerns"] else "Nominal operational status."

    if report_download_endpoint is None and static_mode:
        import os
        report_download_endpoint = os.environ.get("REPORT_DOWNLOAD_FORM_ENDPOINT") or ""

    download_section = ""
    if report_download_endpoint:
        ep_esc = _esc(report_download_endpoint)
        file_esc = _esc(report_download_file)
        download_section = (
            f'<section id="report-download" class="panel" aria-labelledby="dl-heading">\n'
            f'  <h2 id="dl-heading">Download Comprehensive PDF Report</h2>\n'
            f'  <form action="{ep_esc}" method="POST" data-report-file="{file_esc}">\n'
            f'    <label for="dl-email">Operator / Researcher Email (optional): </label>\n'
            f'    <input id="dl-email" type="email" name="email" placeholder="name@example.org">\n'
            f'    <input type="hidden" name="report_file" value="{file_esc}">\n'
            f'    <button type="submit">Request / Log PDF Download</button>\n'
            f'  </form>\n'
            f'  <p><a href="{file_esc}" download>Direct PDF Download ({file_esc})</a> | <a href="report_snapshot.json">Snapshot JSON</a></p>\n'
            f'</section>'
        )

    return dash_tpl.format(
        asset_prefix=_esc(asset_prefix),
        static_mode=_esc("true" if static_mode else "false"),
        generated_at=_esc(snap.get("generated_at")),
        forecast_issued_at=_esc(fc["nowcast_issued_at"]),
        quality_banner=banner_html,
        risk_class=_esc(risk_class),
        risk_level=_esc(risk_level),
        risk_score_display=_esc(exec_sec["score_display"]),
        risk_concerns=_esc(concerns_str),
        provenance_panel=provenance_html,
        condition_cards=condition_cards_html,
        forecast_section="\n".join(fc_items),
        diagnostics_section=diag_html,
        incident_cards=incident_cards_html,
        plates_section=plates_html,
        download_section=download_section,
        run_id=_esc(snap.get("run_id")),
    )


def render_verification_html(summary: Dict[str, Any]) -> str:
    """Render HTML forecast verification summary with strict HTML escaping."""
    tpl = _load_template("verification.html")
    rows: List[str] = []
    for ver, horizons in sorted((summary.get("by_model_version") or {}).items()):
        for horizon, metrics in sorted(horizons.items()):
            cont = metrics.get("continuous") or {}
            iv = metrics.get("interval") or {}
            rows.append(
                f"<tr><td>{_esc(ver)}</td><td>{_esc(horizon)}</td>"
                f"<td>{_esc(cont.get('n'))}</td><td>{_esc(format_number(cont.get('mae'), '.2f'))}</td>"
                f"<td>{_esc(format_number(cont.get('rmse'), '.2f'))}</td>"
                f"<td>{_esc(format_number(cont.get('skill_vs_persistence'), '.3f'))}</td>"
                f"<td>{_esc(format_number(iv.get('empirical_coverage'), '.2f'))} / {_esc(format_number(iv.get('mean_interval_width'), '.1f'))} nT</td></tr>"
            )
    rows_html = "\n".join(rows) if rows else "<tr><td colspan='7'>No verified targets matched yet.</td></tr>"
    return tpl.format(
        truth_mode=_esc(summary.get("truth_mode", "as_known_then")),
        total_matched=_esc(summary.get("total_matched", 0)),
        verification_rows=rows_html,
    )
