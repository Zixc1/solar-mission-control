"""HTML dashboard & verification renderer using assets/templates/ with strict escaping."""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from solar_mission_control.domain.incidents import AlertIncident
from solar_mission_control.domain.snapshots import ReportSnapshot, unfreeze_value
from solar_mission_control.processing.finite_numbers import is_finite_number
from solar_mission_control.reporting.formatting import format_number, format_percent
from solar_mission_control.reporting.plate_registry import PlateRecord
from solar_mission_control.reporting.sections import (
    build_conditions_section,
    build_diagnostics_section,
    build_events_section,
    build_executive_section,
    build_forecast_section,
    build_quality_section,
)
from solar_mission_control.reporting.text_report import compute_system_impacts, render_text_report


def _load_template(rel_path: str) -> str:
    here = Path(__file__).resolve().parent.parent / "assets" / "templates" / rel_path
    if here.is_file():
        return here.read_text(encoding="utf-8")
    return ""


def _esc(val: Any) -> str:
    return html.escape("" if val is None else str(val), quote=True)


def _render_plate_card(p: PlateRecord, idx: int = 1) -> str:
    obs = _esc(p.observation_time_utc or "N/A")
    src = _esc(p.source or "Operational Pipeline")
    cap_html = f'<p class="plate-caption">{_esc(p.caption)}</p>' if p.caption else ""
    cat = _esc(p.category or "figure")
    src_path = _esc(p.relative_path)
    title = _esc(p.title)
    pnum = p.plate_number or idx
    fname = _esc(Path(str(p.relative_path)).name)

    dims_rows = ""
    if p.source_dimensions or p.final_dimensions or p.science_fill_percent is not None:
        fill_str = f"{p.science_fill_percent}%" if p.science_fill_percent is not None else "N/A"
        dims_rows = (
            f"<dt>Source dimensions</dt><dd>{_esc(p.source_dimensions or 'N/A')}</dd>"
            f"<dt>Output dimensions</dt><dd>{_esc(p.final_dimensions or 'N/A')}</dd>"
            f"<dt>Science fill</dt><dd>{_esc(fill_str)}</dd>"
        )

    controls = (
        f'<div class="image-controls">'
        f'<button type="button" class="image-action open-image" data-src="{src_path}" data-title="{title}" data-meta="Obs: {obs} | Source: {src}">Enlarge</button>'
        f'<a class="image-action" href="{src_path}" download="{fname}">Download PNG</a>'
        f'<button type="button" class="image-action copy-time" data-time="{obs}">Copy time</button>'
        f'</div>'
    )
    meta_details = (
        f"<details><summary>Show technical metadata</summary><dl class=\"meta-grid\">"
        f"<dt>Provider</dt><dd>{src}</dd>"
        f"<dt>Observed UTC</dt><dd>{obs}</dd>"
        f"<dt>Category</dt><dd>{cat}</dd>"
        f"{dims_rows}"
        f"</dl></details>"
    )
    return (
        f'<figure class="card plate-card" data-category="{cat}">'
        f'<figcaption><div class="plate-header"><div><span class="plate-num">PLATE {pnum}</span><strong>{title}</strong></div>'
        f'<span class="badge status-valid">{cat.upper()}</span></div>'
        f'<div class="plate-meta">Obs: {obs} | Source: {src}</div></figcaption>'
        f'<button type="button" class="image-btn open-image" data-src="{src_path}" data-title="{title}" data-meta="Obs: {obs} | Source: {src}" aria-label="Expand {title}">'
        f'<img src="{src_path}" alt="{title}" loading="lazy"></button>'
        f"{cap_html}{controls}{meta_details}</figure>"
    )


def _render_events_section(snap: Dict[str, Any], diag: Dict[str, Any]) -> str:
    evs = build_events_section(snap)
    raw = evs["events"]
    summary_cards = (
        '<div class="events-summary-grid">'
        f'<div class="card"><h3>Solar Flares</h3><div class="card-value">{evs["flare_count"]}</div></div>'
        f'<div class="card"><h3>CMEs / Analyses</h3><div class="card-value">{evs["cme_count"]} / {len(raw.get("cme_analyses") or [])}</div></div>'
        f'<div class="card"><h3>Storms (GST) / HSS</h3><div class="card-value">{evs["storm_count"]} / {len(raw.get("hss") or [])}</div></div>'
        f'<div class="card"><h3>Shocks / SEPs / MPC / RBE</h3><div class="card-value">{evs["shock_count"]} / {evs["sep_count"]} / {len(raw.get("mpc") or [])} / {len(raw.get("rbe") or [])}</div></div>'
        "</div>"
    )

    cme_arrivals = diag.get("cme_arrivals") or []
    cme_cards_html = ""
    if cme_arrivals:
        cards = []
        for idx, c in enumerate(cme_arrivals[:6], 1):
            v3d = f"{format_number(c.get('v_3d_deprojected_kms'), '.0f')} km/s" if is_finite_number(c.get("v_3d_deprojected_kms")) else "N/A"
            cards.append(
                f'<article class="card"><h3>Earth-Directed CME {idx}</h3>'
                f'<dl class="meta-grid">'
                f'<dt>Launch</dt><dd>{_esc(str(c.get("start_time") or "N/A")[:16])} UTC</dd>'
                f'<dt>POS Speed</dt><dd>{_esc(format_number(c.get("speed_kms"), ".0f"))} km/s</dd>'
                f'<dt>3D Speed (STEREO)</dt><dd>{_esc(v3d)}</dd>'
                f'<dt>ETA Window</dt><dd>{_esc(str(c.get("lower_utc") or "")[:16])} .. {_esc(str(c.get("upper_utc") or "")[:16])}</dd>'
                f'<dt>Method</dt><dd>{_esc(c.get("method") or "Screening")}</dd>'
                f'</dl></article>'
            )
        cme_cards_html = f'<h3>Earth-Directed CME Arrival Screening</h3><div class="cards-grid">{"".join(cards)}</div>'

    regions = (diag.get("conditions_extra") or {}).get("active_regions") or []
    ar_html = ""
    if regions:
        ar_rows = "".join(
            f"<tr><td>AR {_esc(r.get('region'))}</td><td>{_esc(r.get('location') or 'N/A')}</td>"
            f"<td>{_esc(format_number(r.get('area'), '.0f'))} msh</td><td>{_esc(r.get('mag_class') or '')} ({_esc(r.get('complexity') or '')})</td>"
            f"<td>{_esc(format_percent(r.get('c_flare_probability')))} / {_esc(format_percent(r.get('m_flare_probability')))} / {_esc(format_percent(r.get('x_flare_probability')))}</td></tr>"
            for r in regions[:8]
        )
        ar_html = (
            '<h3>NOAA Active Regions</h3><div class="table-wrap"><table class="events-table"><thead><tr>'
            '<th>Region</th><th>Location</th><th>Area</th><th>Magnetic Class</th><th>24h C / M / X Prob</th>'
            f'</tr></thead><tbody>{ar_rows}</tbody></table></div>'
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
        '<div class="table-wrap"><table class="events-table"><thead><tr>'
        '<th>Type</th><th>Time (UTC)</th><th>Magnitude / Speed</th><th>Notes / Location</th>'
        f"</tr></thead><tbody>{''.join(rows_html)}</tbody></table></div>"
        if rows_html
        else '<p class="muted">No flares or CME events recorded in the current lookback window.</p>'
    )
    return summary_cards + cme_cards_html + ar_html + table_html


def _render_imagery_section(
    snap: Dict[str, Any],
    imagery_plates: Sequence[PlateRecord],
    unavailable_plates: Sequence[Dict[str, Any]],
) -> str:
    sci = snap.get("science_context") or {}
    sunpy_info = sci.get("sunpy") or {}
    if sunpy_info:
        raw_ver = sunpy_info.get("sunpy_version")
        sunpy_ver = f"v{_esc(raw_ver)}" if raw_ver else "Not installed"
        fits_n = int(sunpy_info.get("fits_rendered_count") or 0)
        ql_n = int(sunpy_info.get("quicklook_count") or 0)
        jsoc_state = "configured" if sunpy_info.get("jsoc_email_configured") else "unset"
        err_html = f' | <strong>Status:</strong> {_esc(sunpy_info["error"])}' if sunpy_info.get("error") else ""
        banner = (
            f'<div class="sunpy-summary"><strong>SunPy Engine:</strong> {sunpy_ver} '
            f'| <strong>VSO/JSOC FITS Rendered:</strong> {fits_n} '
            f'| <strong>Official Observatory Quicklooks:</strong> {ql_n} '
            f'| <strong>JSOC Email:</strong> {jsoc_state}{err_html}</div>'
        )
    else:
        banner = '<div class="sunpy-summary">Context-only solar observatory imagery (does not alter operational risk score).</div>'

    filter_bar = (
        '<div class="filter-bar" role="group" aria-label="Solar imagery filters">'
        '<button type="button" class="filter-btn active" data-filter="all">All</button>'
        '<button type="button" class="filter-btn" data-filter="sdo">SDO</button>'
        '<button type="button" class="filter-btn" data-filter="lasco">LASCO</button>'
        '<button type="button" class="filter-btn" data-filter="stereo">STEREO-A</button>'
        '<button type="button" class="filter-btn" data-filter="aurora">Aurora</button>'
        '<button type="button" class="filter-btn" data-filter="synoptic">Synoptic</button>'
        '<button type="button" class="filter-btn" data-filter="lyra">LYRA</button>'
        '<button type="button" class="filter-btn" data-filter="psp">PSP</button>'
        '</div>'
    )
    cards = (
        f'<div class="plates-grid imagery-grid">{"".join(_render_plate_card(p, i) for i, p in enumerate(imagery_plates, 1))}</div>'
        if imagery_plates
        else '<p class="muted">No solar observatory imagery attached to this cycle.</p>'
    )
    unavail_html = ""
    if unavailable_plates:
        u_cards = "".join(
            f'<article class="unavailable-card" role="status"><div class="unavailable-icon" aria-hidden="true">N/A</div>'
            f'<div><h3>{_esc(u.get("title") or u.get("key"))}</h3><p><strong>PRODUCT UNAVAILABLE</strong></p>'
            f'<p class="muted">{_esc(u.get("reason") or "Unavailable")}</p></div></article>'
            for u in unavailable_plates
        )
        unavail_html = f'<div class="unavailable-grid">{u_cards}</div>'
    return banner + filter_bar + cards + unavail_html


def render_html_dashboard(
    snapshot: ReportSnapshot | Dict[str, Any],
    *,
    plates: Sequence[PlateRecord] = (),
    incidents: Sequence[AlertIncident] = (),
    asset_prefix: str = "/",
    static_mode: bool = False,
    report_download_endpoint: Optional[str] = None,
    report_download_file: str = "solar_mission_control_report.pdf",
    unavailable_plates: Sequence[Dict[str, Any]] = (),
) -> str:
    """Render HTML operational dashboard directly from one immutable ReportSnapshot."""
    snap = snapshot.to_dict() if isinstance(snapshot, ReportSnapshot) else unfreeze_value(snapshot)
    exec_sec = build_executive_section(snap)
    conds = build_conditions_section(snap)
    fc = build_forecast_section(snap)
    qual = build_quality_section(snap)
    diag = build_diagnostics_section(snap)
    evs = build_events_section(snap)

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
            f'<div class="card status-nominal"><h3>SWPC Forecast Outlook</h3>'
            f'<p>Level: <strong>{_esc(fc["outlook_level"])}</strong> | Peak Kp: <strong>{_esc(fc["peak_kp_display"])}</strong></p>'
            f'<p>M-Flare: {_esc(fc["m_flare_prob_display"])} | X-Flare: {_esc(fc["x_flare_prob_display"])}</p></div>'
        )
    else:
        fc_items.append(
            '<div class="card status-unavailable"><h3>SWPC Forecast Outlook</h3>'
            '<span class="badge">Unavailable</span><p>Forecast outlook unavailable (not coerced to 0%).</p></div>'
        )

    if fc["nowcast_available"]:
        rows = "".join(
            f"<li>+{_esc(h)}: Dst <strong>{_esc(format_number(p.get('dst_nt'), '.1f'))} nT</strong> "
            f"(Spread: {_esc(format_number(p.get('ensemble_mean_minus_std_nt'), '.1f'))} to {_esc(format_number(p.get('ensemble_mean_plus_std_nt'), '.1f'))} nT)</li>"
            for h, p in sorted(fc["nowcast_predictions"].items())
        )
        fc_items.append(
            f'<div class="card status-valid"><h3>Operational Dst Nowcast Ensemble</h3>'
            f'<p>Issued: {_esc(fc["nowcast_issued_at"])} | L1: {_esc(fc["nowcast_selected_l1"])}</p>'
            f'<ul>{rows}</ul><small>Spread interpretation: {_esc(fc["spread_interpretation"])}</small></div>'
        )
    else:
        fc_items.append(
            '<div class="card status-unavailable"><h3>Operational Dst Nowcast</h3>'
            '<span class="badge">Insufficient evidence</span><p>Insufficient aligned archive for nowcast.</p></div>'
        )

    mp = diag["magnetopause"]
    aur = diag["auroral"]
    coup = diag["coupling"]
    shk = diag["shock"]
    stereo = diag["stereo_geometry"]
    analogs = diag["storm_analogs"]
    trend = diag["risk_trend_24h"]
    impacts = compute_system_impacts(snap.get("risk") or {})
    impact_rows = "".join(f"<li><strong>{_esc(lvl)}</strong> | {_esc(sys_name)}</li>" for sys_name, lvl in impacts)

    analog_str = (
        "; ".join(f"{a.get('name')} ({a.get('similarity')}%)" for a in analogs)
        if analogs
        else "Quiet / nominal conditions — no historical storm analog triggered."
    )
    diag_html = (
        f'<div class="card"><h3>Magnetopause Standoff (Shue 1998)</h3>'
        f'<div class="card-value">{_esc(format_number(mp.get("standoff_re"), ".2f"))} R_E</div>'
        f'<p class="muted">GEO compression (6.6 R_E): {"YES" if mp.get("geosynchronous_compression") else "NO"}</p></div>'
        f'<div class="card"><h3>Auroral Equatorward Screening</h3>'
        f'<div class="card-value">{_esc(format_number(aur.get("equatorward_geomag_lat_deg"), ".1f"))} deg</div>'
        f'<p class="muted">{_esc(aur.get("visibility_band", "UNAVAILABLE"))}</p></div>'
        f'<div class="card"><h3>Magnetosphere Coupling</h3>'
        f'<p>Boyle: <strong>{_esc(format_number(coup.get("polar_cap_potential_kv"), ".1f"))} kV</strong> | '
        f'Akasofu eps: <strong>{_esc(format_number(coup.get("akasofu_epsilon_gw"), ".1f"))} GW</strong></p>'
        f'<p class="muted">FAC Index: {_esc(format_number(coup.get("fac_activity_index"), ".2f"))}/10 | Newell: {_esc(format_number(coup.get("newell_coupling"), ".1f"))}</p></div>'
        f'<div class="card"><h3>L1 Shock &amp; Coplanarity</h3>'
        f'<p><strong>{_esc(shk.get("summary", "No shock"))}</strong></p>'
        f'<p class="muted">theta_Bn: {_esc(format_number(shk.get("coplanarity_angle_deg"), ".1f"))} deg | n2/n1: {_esc(format_number(shk.get("density_ratio"), ".2f"))} | B2/B1: {_esc(format_number(shk.get("bt_ratio"), ".2f"))}</p></div>'
        f'<div class="card"><h3>STEREO-A &amp; 24h Risk Trend</h3>'
        f'<p>STEREO-A Sep: <strong>{_esc(format_number(stereo.get("separation_deg"), "+.1f"))} deg HEE</strong></p>'
        f'<p class="muted">24h Risk Trend: {_esc(trend.get("label", "INSUFFICIENT DATA"))}</p>'
        f'<p class="muted">Storm Analogs: {_esc(analog_str)}</p></div>'
        f'<div class="card"><h3>System Impact Matrix</h3><ul class="provenance">{impact_rows}</ul></div>'
    )

    l1_val = snap.get("l1_validation") or {}
    l1_sources = l1_val.get("sources") or {}
    if l1_sources:
        l1_rows = "".join(
            f"<tr><td><strong>{_esc(src)}</strong></td>"
            f"<td>{'ACTIVE' if sm.get('active') else ('ELIGIBLE' if sm.get('eligible') else 'STALE')}</td>"
            f"<td>{_esc(format_number(sm.get('median_speed'), '.0f'))} km/s</td>"
            f"<td>{_esc(format_number(sm.get('median_bz'), '+.1f'))} nT</td>"
            f"<td>{_esc(format_number(sm.get('median_bt'), '.1f'))} nT</td>"
            f"<td>{_esc(sm.get('sample_count', 0))}</td></tr>"
            for src, sm in sorted(l1_sources.items())
        )
        l1_fleet_table = (
            '<div class="table-wrap"><table class="events-table"><thead><tr>'
            '<th>Spacecraft</th><th>Role</th><th>Median Speed</th><th>Median Bz</th><th>Median |B|</th><th>Samples</th>'
            f'</tr></thead><tbody>{l1_rows}</tbody></table></div>'
        )
    else:
        l1_fleet_table = '<p class="muted">No L1 fleet cross-validation records in snapshot.</p>'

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
        incident_cards_html = '<p class="muted">No active operational alert incidents.</p>'

    extra = diag["conditions_extra"]
    swpc_alerts_info = extra.get("swpc_alerts") or {}
    swpc_active = swpc_alerts_info.get("active") or []
    swpc_alerts_html = ""
    if swpc_active:
        al_rows = "".join(
            f"<tr><td>{_esc(a.get('severity'))}</td><td>{_esc(a.get('alert_type'))}</td><td>{_esc(a.get('issue_datetime'))}</td><td>{_esc(str(a.get('message') or '')[:180])}</td></tr>"
            for a in swpc_active[:6]
        )
        swpc_alerts_html = (
            '<h3>Effective NOAA SWPC Bulletins</h3><div class="table-wrap"><table class="events-table"><thead><tr>'
            '<th>Severity</th><th>Type</th><th>Issued</th><th>Summary</th>'
            f'</tr></thead><tbody>{al_rows}</tbody></table></div>'
        )

    all_plates = list(plates)
    figure_plates = [p for p in all_plates if (p.category or "figure") == "figure"]
    imagery_plates = [p for p in all_plates if (p.category or "figure") != "figure"]

    forecast_plates = [p for p in figure_plates if p.section == "forecast" or p.key in ("risk_timeline", "risk_trend", "geomagnetic", "auroral_boundary")]
    sw_plates = [p for p in figure_plates if p.section == "solar-wind" or p.key == "solar_wind"]
    ev_plates = [p for p in figure_plates if p not in forecast_plates and p not in sw_plates]

    forecast_plates_html = "\n".join(_render_plate_card(p, i) for i, p in enumerate(forecast_plates, 1)) or '<p class="muted">No forecast figures generated.</p>'
    sw_plates_html = "\n".join(_render_plate_card(p, i) for i, p in enumerate(sw_plates, 1)) or '<p class="muted">No solar wind stack generated.</p>'
    ev_plates_html = "\n".join(_render_plate_card(p, i) for i, p in enumerate(ev_plates, 1)) or '<p class="muted">No event figures generated.</p>'

    interactive_html = (
        f'<iframe src="{_esc(asset_prefix)}interactive_timeline.html" class="interactive-frame" title="Interactive Operational Risk Timeline" loading="lazy"></iframe>'
        if static_mode
        else ""
    )

    events_html = _render_events_section(snap, diag)
    all_unavail = list(unavailable_plates or diag.get("unavailable_plates") or [])
    imagery_html = _render_imagery_section(snap, imagery_plates, all_unavail)

    spark = extra.get("l1_sparkline") or {"labels": [], "speed": [], "bz": []}
    static_telemetry_json = json.dumps(spark, ensure_ascii=False).replace("<", "\\u003c")
    live_chart_block = (
        '<div class="live-chart-card">'
        '<div class="plate-header"><strong>24-Hour L1 Solar Wind &amp; IMF Bz Stream</strong>'
        '<span id="chart-stream-badge" class="badge status-valid">SNAPSHOT</span></div>'
        '<div class="live-chart-wrap"><canvas id="live-telemetry-chart"></canvas></div>'
        '</div>'
    )

    dq_feeds = list(((snap.get("data_quality") or {}).get("feeds") or {}).values())
    if dq_feeds:
        h_rows = "".join(
            f"<tr><td><strong>{_esc(f.get('product'))}</strong></td><td>{_esc(f.get('provider'))}</td>"
            f"<td><span class=\"badge status-{'valid' if f.get('quality_status') == 'VALID' else 'unavailable'}\">{_esc(f.get('quality_status'))}</span></td>"
            f"<td>{_esc(f.get('valid_count', 0))} / {_esc(f.get('invalid_count', 0))}</td>"
            f"<td>{_esc(f.get('retrieved_at') or 'N/A')}</td><td>{_esc(f.get('error') or 'None')}</td></tr>"
            for f in dq_feeds
        )
        health_table_section = (
            '<div class="table-wrap"><table id="health-table" class="events-table"><thead><tr>'
            '<th>Feed</th><th>Provider</th><th>Status</th><th>Valid / Invalid</th><th>Retrieved UTC</th><th>Notes</th>'
            f'</tr></thead><tbody>{h_rows}</tbody></table></div>'
            '<div class="image-controls"><button id="download-health-csv" type="button" class="image-action">Download Health CSV</button></div>'
        )
    else:
        health_table_section = '<p class="muted">Per-feed provenance ledger populated during live acquisition runs.</p>'

    text_report_html = (
        '<details class="full-report"><summary>Open Complete 14-Section Text Report</summary>'
        f'<pre>{_esc(render_text_report(snap, plates=all_plates))}</pre></details>'
    )

    risk_raw = snap.get("risk") or {}
    risk_score_num = risk_raw.get("score")
    risk_level = str(exec_sec["level"])
    risk_class = "unavailable" if risk_level == "UNAVAILABLE" else risk_level.lower()
    risk_gauge_score = int(round(float(risk_score_num))) if exec_sec["available"] and is_finite_number(risk_score_num) else 0
    risk_gauge_text = f"{risk_gauge_score}" if exec_sec["available"] and is_finite_number(risk_score_num) else "N/A"
    concerns_str = "; ".join(exec_sec["concerns"]) if exec_sec["concerns"] else "Nominal operational status."

    usable_n = sum(1 for f in dq_feeds if f.get("quality_status") == "VALID")
    total_n = len(dq_feeds) or 1
    conf_pct = round((usable_n / total_n) * 100.0) if dq_feeds else (100 if qual["required_ready"] else 0)
    probs = extra.get("flare_probabilities") or {}
    executive_cards = (
        f'<article class="card"><h3>Current state</h3><div class="big">{_esc(risk_level)}</div>'
        f'<p class="muted">Composite: {_esc(exec_sec["score_display"])} | Dominant: {_esc(exec_sec["dominant_factor"])}</p></article>'
        f'<article class="card"><h3>Next 48 hours</h3><div class="big">Kp {_esc(fc["peak_kp_display"])}</div>'
        f'<p class="muted">M: {_esc(format_percent(probs.get("m_class_1_day")))} | X: {_esc(format_percent(probs.get("x_class_1_day")))} | Earth CMEs: {len(diag["cme_arrivals"])}</p></article>'
        f'<article class="card"><h3>Main concern</h3><div class="big">{_esc(exec_sec["dominant_factor"])}</div>'
        f'<p class="muted">{_esc((exec_sec["concerns"] or ["None"])[0])}</p></article>'
        f'<article class="card"><h3>Data status</h3><div class="big">{usable_n}/{total_n}</div>'
        f'<p class="muted">Confidence {conf_pct}% | DONKI: {_esc(qual["donki_status"])}</p></article>'
    )
    threats_html = (
        '<ul class="threat-list">' + "".join(f"<li>{_esc(t)}</li>" for t in diag["threats"][:8]) + "</ul>"
        if diag["threats"]
        else ""
    )

    sw_c = (snap.get("conditions") or {}).get("solar_wind") or {}
    gm_c = (snap.get("conditions") or {}).get("geomagnetic") or {}
    ribbon_kp = format_number(gm_c.get("kp"), ".1f")
    ribbon_speed = f"{format_number(sw_c.get('speed'), '.0f')} km/s" if is_finite_number(sw_c.get("speed")) else "N/A"
    ribbon_bz = f"{format_number(sw_c.get('bz'), '+.1f')} nT" if is_finite_number(sw_c.get("bz")) else "N/A"
    ribbon_xray = str(extra.get("xray_class") or "N/A")
    ribbon_time = str(snap.get("generated_at") or "")[11:16] + " UTC" if len(str(snap.get("generated_at") or "")) >= 16 else "N/A"

    if report_download_endpoint is None and static_mode:
        import os
        report_download_endpoint = os.environ.get("REPORT_DOWNLOAD_FORM_ENDPOINT") or ""

    download_section = ""
    header_download_btn = ""
    if report_download_endpoint:
        ep_esc = _esc(report_download_endpoint)
        file_esc = _esc(report_download_file)
        header_download_btn = '<button id="download-report-open" type="button" class="btn-primary">Download PDF</button>'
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
        header_download_btn=header_download_btn,
        ribbon_kp=_esc(ribbon_kp),
        ribbon_speed=_esc(ribbon_speed),
        ribbon_bz=_esc(ribbon_bz),
        ribbon_xray=_esc(ribbon_xray),
        ribbon_time=_esc(ribbon_time),
        risk_class=_esc(risk_class),
        risk_level=_esc(risk_level),
        risk_score_display=_esc(exec_sec["score_display"]),
        risk_gauge_score=risk_gauge_score,
        risk_gauge_text=_esc(risk_gauge_text),
        executive_cards=executive_cards,
        risk_concerns=_esc(concerns_str),
        threats_html=threats_html,
        provenance_panel=provenance_html,
        condition_cards=condition_cards_html,
        forecast_section="\n".join(fc_items),
        live_chart_block=live_chart_block,
        interactive_section=interactive_html,
        forecast_plates_section=forecast_plates_html,
        diagnostics_section=diag_html,
        l1_fleet_table=l1_fleet_table,
        solar_wind_plates_section=sw_plates_html,
        events_section=events_html,
        events_plates_section=ev_plates_html,
        incident_cards=incident_cards_html,
        swpc_alerts_html=swpc_alerts_html,
        imagery_section=imagery_html,
        health_table_section=health_table_section,
        download_section=download_section,
        text_report_section=text_report_html,
        static_telemetry_json=static_telemetry_json,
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
