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
    build_events_section,
    build_executive_section,
    build_forecast_section,
    build_quality_section,
)
from solar_mission_control.reporting.text_report import render_text_report


def _load_template(rel_path: str) -> str:
    here = Path(__file__).resolve().parent.parent / "assets" / "templates" / rel_path
    if here.is_file():
        return here.read_text(encoding="utf-8")
    return ""


def _esc(val: Any) -> str:
    return html.escape("" if val is None else str(val), quote=True)


def _render_plate_card(p: PlateRecord) -> str:
    obs = _esc(p.observation_time_utc or "N/A")
    src = _esc(p.source or "Operational Pipeline")
    cap_html = f"<p class='plate-caption'>{_esc(p.caption)}</p>" if p.caption else ""
    cat = _esc(p.category or "figure")
    src_path = _esc(p.relative_path)
    title = _esc(p.title)
    return (
        f"<figure class='card plate-card' data-category='{cat}'>"
        f"<figcaption><div class='plate-header'><strong>{title}</strong>"
        f"<span class='badge status-valid'>{cat.upper()}</span></div>"
        f"<div class='plate-meta'>Obs: {obs} | Source: {src}</div></figcaption>"
        f"<button type='button' class='image-btn open-image' data-src='{src_path}' data-title='{title}' data-meta='Obs: {obs} | Source: {src}' aria-label='Expand {title}'>"
        f"<img src='{src_path}' alt='{title}' loading='lazy'></button>"
        f"{cap_html}</figure>"
    )


def _render_events_section(snap: Dict[str, Any]) -> str:
    evs = build_events_section(snap)
    raw = evs["events"]
    summary_cards = (
        "<div class='events-summary-grid'>"
        f"<div class='card'><h3>Solar Flares</h3><div class='card-value'>{evs['flare_count']}</div></div>"
        f"<div class='card'><h3>CMEs</h3><div class='card-value'>{evs['cme_count']}</div></div>"
        f"<div class='card'><h3>Geomagnetic Storms</h3><div class='card-value'>{evs['storm_count']}</div></div>"
        f"<div class='card'><h3>IP Shocks / SEPs</h3><div class='card-value'>{evs['shock_count']} / {evs['sep_count']}</div></div>"
        "</div>"
    )
    rows_html: List[str] = []
    for f in (raw.get("flares") or [])[:5]:
        rows_html.append(
            f"<tr><td>Flare</td><td>{_esc(f.get('peak_time') or f.get('begin_time') or 'N/A')}</td>"
            f"<td><strong>{_esc(f.get('class_type') or 'Flare')}</strong></td>"
            f"<td>{_esc(f.get('source_location') or '')} AR {_esc(f.get('active_region') or '-')}</td></tr>"
        )
    for c in (raw.get("cmes") or [])[:8]:
        earth = "Earth-Directed" if c.get("is_earth_directed") else "Off-Axis"
        sp = format_number(c.get("speed_kms"), ".0f")
        rows_html.append(
            f"<tr><td>CME</td><td>{_esc(c.get('start_time') or 'N/A')}</td>"
            f"<td><strong>{sp} km/s</strong> ({_esc(earth)})</td>"
            f"<td>{_esc((c.get('note') or c.get('activity_id') or '')[:95])}</td></tr>"
        )
    table_html = (
        "<div class='table-wrap'><table class='events-table'><thead><tr>"
        "<th>Type</th><th>Time (UTC)</th><th>Magnitude / Speed</th><th>Notes / Location</th>"
        f"</tr></thead><tbody>{''.join(rows_html)}</tbody></table></div>"
        if rows_html
        else "<p class='muted'>No flares or CME events recorded in the current lookback window.</p>"
    )
    return summary_cards + table_html


def _render_imagery_section(snap: Dict[str, Any], imagery_plates: Sequence[PlateRecord]) -> str:
    sci = snap.get("science_context") or {}
    sunpy_info = sci.get("sunpy") or {}
    if sunpy_info:
        sunpy_ver = _esc(sunpy_info.get("sunpy_version") or "not installed")
        fits_n = int(sunpy_info.get("fits_rendered_count") or 0)
        ql_n = int(sunpy_info.get("quicklook_count") or 0)
        jsoc_state = "configured" if sunpy_info.get("jsoc_email_configured") else "unset"
        banner = (
            f"<div class='sunpy-summary'><strong>SunPy Engine:</strong> v{sunpy_ver} "
            f"| <strong>VSO/JSOC FITS Rendered:</strong> {fits_n} "
            f"| <strong>Official Observatory Quicklooks:</strong> {ql_n} "
            f"| <strong>JSOC Email:</strong> {jsoc_state}</div>"
        )
    else:
        banner = "<div class='sunpy-summary'>Context-only solar observatory imagery (does not alter operational risk score).</div>"

    filter_bar = (
        "<div class='filter-bar' role='group' aria-label='Solar imagery filters'>"
        "<button type='button' class='filter-btn active' data-filter='all'>All</button>"
        "<button type='button' class='filter-btn' data-filter='sdo'>SDO</button>"
        "<button type='button' class='filter-btn' data-filter='lasco'>LASCO</button>"
        "<button type='button' class='filter-btn' data-filter='stereo'>STEREO-A</button>"
        "<button type='button' class='filter-btn' data-filter='aurora'>Aurora</button>"
        "<button type='button' class='filter-btn' data-filter='synoptic'>Synoptic</button>"
        "</div>"
    )
    cards = (
        f"<div class='plates-grid imagery-grid'>{''.join(_render_plate_card(p) for p in imagery_plates)}</div>"
        if imagery_plates
        else "<p class='muted'>No solar observatory imagery attached to this cycle (enable live network report or check SunPy/quicklook availability).</p>"
    )
    return banner + filter_bar + cards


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

    figure_plates = [p for p in plates if (p.category or "figure") == "figure"]
    imagery_plates = [p for p in plates if (p.category or "figure") != "figure"]

    plates_html = (
        "\n".join(_render_plate_card(p) for p in figure_plates)
        if figure_plates
        else "<p class='muted'>No figures generated for this cycle.</p>"
    )
    interactive_html = (
        f"<iframe src='{_esc(asset_prefix)}interactive_timeline.html' class='interactive-frame' title='Interactive Operational Risk Timeline' loading='lazy'></iframe>"
        if static_mode
        else ""
    )
    events_html = _render_events_section(snap)
    imagery_html = _render_imagery_section(snap, imagery_plates)
    text_report_html = (
        f"<details class='full-report'><summary>Open Complete Text Report</summary>"
        f"<pre>{_esc(render_text_report(snap))}</pre></details>"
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
            f'  <form id="download-form" class="download-form" action="{ep_esc}" method="POST" data-download-endpoint="{ep_esc}" data-report-file="{file_esc}">\n'
            f'    <div class="form-row">\n'
            f'      <label for="download-email">Operator / Researcher Email: </label>\n'
            f'      <input id="download-email" type="email" name="email" autocomplete="email" required maxlength="254" placeholder="name@example.org">\n'
            f'    </div>\n'
            f'    <label class="consent-row" for="download-consent">\n'
            f'      <input id="download-consent" type="checkbox" name="consent" value="yes" required>\n'
            f'      <span>I consent to my email being recorded by the site owner for this PDF report download.</span>\n'
            f'    </label>\n'
            f'    <input type="hidden" name="subject" value="Solar Mission Control full report download">\n'
            f'    <input type="hidden" name="recipient_reference" value="ahmed.abdo@science.tanta.edu.eg">\n'
            f'    <input type="hidden" name="report_file" value="{file_esc}">\n'
            f'    <input type="text" name="company" tabindex="-1" autocomplete="off" class="sr-honeypot" aria-hidden="true">\n'
            f'    <div class="form-actions">\n'
            f'      <button id="download-submit" type="submit" class="btn-primary">Record Email &amp; Download PDF</button>\n'
            f'    </div>\n'
            f'    <div id="download-status" class="download-status" role="status" aria-live="polite"></div>\n'
            f'  </form>\n'
            f'  <div class="action-links">\n'
            f'    <a class="action-link" href="{file_esc}" download>Direct PDF Download ({file_esc})</a>\n'
            f'    <a class="action-link" href="report_snapshot.json">Snapshot JSON</a>\n'
            f'    <a class="action-link" href="interactive_timeline.html">Interactive Risk Timeline</a>\n'
            f'    <a class="action-link" href="report.txt">Full Text Report</a>\n'
            f'  </div>\n'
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
        events_section=events_html,
        incident_cards=incident_cards_html,
        interactive_section=interactive_html,
        plates_section=plates_html,
        imagery_section=imagery_html,
        download_section=download_section,
        text_report_section=text_report_html,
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
