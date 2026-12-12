"""HTML dashboard & verification renderer using assets/templates/ with strict escaping."""

from __future__ import annotations

import html
import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from solar_mission_control.core.clock import ensure_utc, utcnow
from solar_mission_control.domain.incidents import AlertIncident
from solar_mission_control.domain.snapshots import ReportSnapshot, unfreeze_value
from solar_mission_control.processing.finite_numbers import is_finite_number
from solar_mission_control.processing.timestamps import parse_utc_timestamp
from solar_mission_control.reporting.formatting import format_cme_eta_phrase, format_hours_days, format_number, format_percent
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
from solar_mission_control.science.flare_history import summarize_flare_history


def _fmt_short_utc(raw_ts: Any) -> str:
    dt = parse_utc_timestamp(raw_ts)
    if dt is not None:
        return ensure_utc(dt).strftime("%Y-%m-%d %H:%M UTC")
    return str(raw_ts or "N/A")


def _load_template(rel_path: str) -> str:
    here = Path(__file__).resolve().parent.parent / "assets" / "templates" / rel_path
    if here.is_file():
        return here.read_text(encoding="utf-8")
    return ""


def _esc(val: Any) -> str:
    return html.escape("" if val is None else str(val), quote=True)


EVENT_PASSED_CUTOFF_HOURS = 10.0


def _truncate_words(text: Any, max_chars: int) -> str:
    """Truncate text cleanly at a word boundary without chopping mid-word."""
    clean = " ".join(str(text or "").split())
    if len(clean) <= max_chars:
        return clean
    cut = clean.rfind(" ", 0, max_chars + 1)
    if cut < max_chars // 2:
        cut = max_chars
    trimmed = clean[:cut].rstrip(" ,;:-")
    return f"{trimmed}..." if trimmed else clean[:max_chars]


def _format_expandable_text(text: Any, preview_chars: int = 240) -> str:
    """Render full text cleanly, using an expandable <details> toggle only when very long."""
    clean = " ".join(str(text or "").split())
    if not clean:
        return ""
    if len(clean) <= preview_chars:
        return _esc(clean)
    preview = _truncate_words(clean, preview_chars)
    return (
        f'<details class="note-expand"><summary>{_esc(preview)}</summary>'
        f'<div class="note-full">{_esc(clean)}</div></details>'
    )


def _is_within_passed_window(
    ts_val: Any,
    ref_dt: datetime,
    *,
    max_hours: float = EVENT_PASSED_CUTOFF_HOURS,
) -> bool:
    """Return True when ``ts_val`` is unparseable or within ``max_hours`` before ``ref_dt``."""
    dt = parse_utc_timestamp(ts_val)
    if dt is None:
        return True
    return dt >= (ref_dt - timedelta(hours=max_hours))


def _is_active_swpc_bulletin(item: Dict[str, Any], ref_dt: datetime) -> bool:
    """Return True when a SWPC bulletin has not expired past ``ref_dt`` or passed >10h ago."""
    valid_to = parse_utc_timestamp(item.get("valid_to"))
    if valid_to is not None:
        return valid_to >= ref_dt
    return _is_within_passed_window(item.get("issue_datetime"), ref_dt)


_SVG_ICONS: Dict[str, str] = {
    "bolt": '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg>',
    "wave": '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/></svg>',
    "compass": '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="10"/><polygon points="16.24 7.76 14.12 14.12 7.76 16.24 9.88 9.88 16.24 7.76"/></svg>',
    "ring": '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="3"/></svg>',
    "wind": '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M17.7 7.7a2.5 2.5 0 1 1 1.8 4.3H2"/><path d="M9.6 4.6A2 2 0 1 1 11 8H2"/><path d="M12.6 19.4A2 2 0 1 0 14 16H2"/></svg>',
    "bell": '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/></svg>',
    "trend": '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="23 6 13.5 15.5 8.5 10.5 1 18"/><polyline points="17 6 23 6 23 12"/></svg>',
    "globe": '<svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="10"/><line x1="2" y1="12" x2="22" y2="12"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/></svg>',
    "radio": '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="2"/><path d="M16.24 7.76a6 6 0 0 1 0 8.49m-8.48-.01a6 6 0 0 1 0-8.49m11.31-2.82a10 10 0 0 1 0 14.14m-14.14 0a10 10 0 0 1 0-14.14"/></svg>',
    "orbit": '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="3"/><ellipse cx="12" cy="12" rx="10" ry="4.5" transform="rotate(-30 12 12)"/><ellipse cx="12" cy="12" rx="10" ry="4.5" transform="rotate(30 12 12)"/></svg>',
    "shield": '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>',
    "link": '<svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/></svg>',
    "search": '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>',
    "check_circle": '<svg viewBox="0 0 24 24" width="20" height="20" fill="currentColor" aria-hidden="true"><path d="M12 2a10 10 0 1 0 10 10A10 10 0 0 0 12 2zm4.71 8.29-5.25 5.25a1 1 0 0 1-1.42 0l-2.75-2.75a1 1 0 1 1 1.42-1.42L10.75 13.4l4.54-4.53a1 1 0 1 1 1.42 1.42z"/></svg>',
    "alert_triangle": '<svg viewBox="0 0 24 24" width="20" height="20" fill="currentColor" aria-hidden="true"><path d="M12 2.5a1.5 1.5 0 0 1 1.31.77l8.5 15.2A1.5 1.5 0 0 1 20.5 20.7h-17a1.5 1.5 0 0 1-1.31-2.23l8.5-15.2A1.5 1.5 0 0 1 12 2.5zm0 6.2a1 1 0 0 0-1 1v4.2a1 1 0 1 0 2 0V9.7a1 1 0 0 0-1-1zm0 8.5a1.15 1.15 0 1 0 1.15 1.15A1.15 1.15 0 0 0 12 17.2z"/></svg>',
    "x_circle": '<svg viewBox="0 0 24 24" width="20" height="20" fill="currentColor" aria-hidden="true"><path d="M12 2a10 10 0 1 0 10 10A10 10 0 0 0 12 2zm3.71 12.29a1 1 0 0 1-1.42 1.42L12 13.41l-2.29 2.3a1 1 0 0 1-1.42-1.42L10.59 12l-2.3-2.29a1 1 0 1 1 1.42-1.42L12 10.59l2.29-2.3a1 1 0 1 1 1.42 1.42L13.41 12z"/></svg>',
}


def _help_btn(key: str, label: str) -> str:
    k_esc = _esc(key)
    lbl_esc = _esc(f"Help for {label}")
    return (
        f'<button type="button" class="help-icon-btn" data-help-key="{k_esc}" '
        f'aria-label="{lbl_esc}" aria-haspopup="dialog" title="Hover for quick summary, click for scientific details">?</button>'
    )


def _scale_severity_class(prefix: str, level: Any) -> str:
    try:
        n = int(level)
    except (TypeError, ValueError):
        return "scale-0"
    if n >= 4:
        return "scale-4"
    if n >= 3:
        return "scale-3"
    if n >= 2:
        return "scale-2"
    if n >= 1:
        return "scale-1"
    return "scale-0"


def _render_plate_card(p: PlateRecord, idx: int = 1, *, has_interactive: bool = False) -> str:
    obs = _esc(p.observation_time_utc or "N/A")
    src = _esc(p.source or "Operational Pipeline")
    cap_html = f'<p class="plate-caption">{_esc(p.caption)}</p>' if p.caption else ""
    cat = _esc(p.category or "figure")
    key = _esc(p.key)
    src_path = _esc(p.relative_path)
    title = _esc(p.title)
    pnum = p.plate_number or idx
    fname = _esc(Path(str(p.relative_path)).name)

    src_lower = str(p.source or "").lower()
    if (p.category or "figure") == "figure":
        badge_cls = "status-valid"
        badge_txt = "INTERACTIVE" if has_interactive else "FIGURE"
    elif "fits" in src_lower:
        badge_cls = "status-valid"
        badge_txt = f"{cat.upper()} FITS"
    elif "fallback" in src_lower or "sdo direct" in src_lower:
        badge_cls = "status-stale"
        badge_txt = "SDO DIRECT"
    else:
        badge_cls = "status-valid"
        badge_txt = cat.upper()

    dims_rows = ""
    if p.source_dimensions or p.final_dimensions or p.science_fill_percent is not None:
        fill_str = f"{p.science_fill_percent}%" if p.science_fill_percent is not None else "N/A"
        dims_rows = (
            f"<dt>Source dimensions</dt><dd>{_esc(p.source_dimensions or 'N/A')}</dd>"
            f"<dt>Output dimensions</dt><dd>{_esc(p.final_dimensions or 'N/A')}</dd>"
            f"<dt>Science fill</dt><dd>{_esc(fill_str)}</dd>"
        )

    if (p.category or "figure") == "figure" and has_interactive:
        visual_body = (
            f'<div class="interactive-chart-stage" data-interactive-chart="{key}"></div>'
            f'<div class="static-png-wrap" hidden>'
            f'<button type="button" class="image-btn open-image" data-src="{src_path}" data-title="{title}" data-meta="Obs: {obs} | Source: {src}" aria-label="Expand {title}">'
            f'<img src="{src_path}" alt="{title}" loading="lazy"></button>'
            f'</div>'
        )
        controls = (
            f'<div class="image-controls">'
            f'<button type="button" class="image-action chart-view-btn active" data-view="interactive">Interactive</button>'
            f'<button type="button" class="image-action chart-view-btn" data-view="static">Static PNG</button>'
            f'<button type="button" class="image-action chart-reset-zoom">Reset Zoom</button>'
            f'<button type="button" class="image-action chart-export-csv">Export CSV</button>'
            f'<button type="button" class="image-action open-image" data-src="{src_path}" data-title="{title}" data-meta="Obs: {obs} | Source: {src}">Enlarge PNG</button>'
            f'<a class="image-action" href="{src_path}" download="{fname}">Download PNG</a>'
            f'</div>'
        )
    else:
        visual_body = (
            f'<button type="button" class="image-btn open-image" data-src="{src_path}" data-title="{title}" data-meta="Obs: {obs} | Source: {src}" aria-label="Expand {title}">'
            f'<img src="{src_path}" alt="{title}" loading="lazy"></button>'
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
        f'<figure class="card plate-card" data-category="{cat}" data-title="{title}">'
        f'<figcaption><div class="plate-header"><div class="plate-title-group"><span class="plate-num">PLATE {pnum}</span> <strong class="plate-title">{title}</strong></div>'
        f'<span class="badge {badge_cls}">{badge_txt}</span></div>'
        f'<div class="plate-meta">Obs: {obs} | Source: {src}</div></figcaption>'
        f'{visual_body}'
        f"{cap_html}{controls}{meta_details}</figure>"
    )


def _filter_active_feed_items(
    diag: Dict[str, Any],
    evs: Dict[str, Any],
    incidents: Sequence[AlertIncident],
    ref_dt: datetime,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]], List[AlertIncident]]:
    """Return active/recent feed items using the exact 10h lookback and SWPC dedup rules."""
    raw = evs.get("events") or {}
    extra = diag.get("conditions_extra") or {}
    swpc_alerts = extra.get("swpc_alerts") or {}
    active_arrival_ids = {
        str(c.get("activity_id") or "").strip()
        for c in (diag.get("cme_arrivals") or ())
        if isinstance(c, dict)
        and c.get("activity_id")
        and not (is_finite_number(c.get("hours_until_arrival")) and float(c["hours_until_arrival"]) < -EVENT_PASSED_CUTOFF_HOURS)
    }

    flares = [
        f for f in (raw.get("flares") or ())
        if isinstance(f, dict) and _is_within_passed_window(f.get("end_time") or f.get("peak_time") or f.get("begin_time"), ref_dt)
    ]
    cmes = [
        c for c in (raw.get("cmes") or ())
        if isinstance(c, dict) and (
            _is_within_passed_window(c.get("start_time"), ref_dt)
            or (bool(c.get("is_earth_directed")) and str(c.get("activity_id") or "").strip() in active_arrival_ids)
        )
    ]

    def _rbe_ts(r: Dict[str, Any]) -> Any:
        return r.get("event_time") or r.get("eventTime") or r.get("start_time")

    rbe_list = [
        r for r in (raw.get("rbe") or ())
        if isinstance(r, dict) and _is_within_passed_window(_rbe_ts(r), ref_dt)
    ]
    swpc_combined = [
        item for item in (swpc_alerts.get("active") or [])
        if isinstance(item, dict) and _is_active_swpc_bulletin(item, ref_dt)
    ]
    seen_swpc = set()
    swpc_dedup: List[Dict[str, Any]] = []
    for item in swpc_combined:
        sig = f"{item.get('issue_datetime')}|{item.get('message', '')[:45]}"
        if sig not in seen_swpc:
            seen_swpc.add(sig)
            swpc_dedup.append(item)
    return flares, cmes, rbe_list, swpc_dedup, list(incidents)


def _render_kpi_ribbon(
    snap: Dict[str, Any],
    diag: Dict[str, Any],
    evs: Dict[str, Any],
    fc: Dict[str, Any],
    incidents: Sequence[AlertIncident],
    *,
    ref_dt: Optional[datetime] = None,
) -> Tuple[str, str]:
    conds = snap.get("conditions") or {}
    meas = conds.get("measurements") or {}
    extra = diag.get("conditions_extra") or {}
    sw = conds.get("solar_wind") or {}
    gm = conds.get("geomagnetic") or {}

    def _obs_meta(key: str) -> Tuple[str, str, str]:
        m = meas.get(key) or {}
        src = str(m.get("source") or "N/A")
        obs = str(m.get("observation_time") or "Unavailable")
        st = str(m.get("quality_status") or "UNAVAILABLE")
        ts = obs[:19].replace("T", " ") + " UTC" if len(obs) >= 16 and "T" in obs else obs
        return src, ts, st

    # 1. X-Ray Flare Class
    xr_src, xr_ts, _ = _obs_meta("xray_flux")
    xr_cls = str(extra.get("xray_class") or "N/A")
    xr_color = "kpi-alert" if xr_cls.startswith("X") else ("kpi-amber" if xr_cls.startswith(("M", "C")) else "kpi-neutral")

    # 2. Proton >10 MeV
    pr_src, pr_ts, _ = _obs_meta("proton_flux_10mev")
    pr_val = (conds.get("protons") or {}).get("flux_10mev")
    pr_disp = format_number(pr_val, ".4f") if is_finite_number(pr_val) and float(pr_val) < 1 else (format_number(pr_val, ".2f") if is_finite_number(pr_val) and float(pr_val) < 10 else format_number(pr_val, ".1f"))
    pr_cls = "kpi-alert" if is_finite_number(pr_val) and float(pr_val) >= 100 else ("kpi-amber" if is_finite_number(pr_val) and float(pr_val) >= 10 else "kpi-neutral")

    # 3. Magnetic Activity Kp
    kp_src, kp_ts, _ = _obs_meta("kp")
    kp_val = gm.get("kp")
    kp_disp = format_number(kp_val, ".2f")
    kp_cls = "kpi-alert" if is_finite_number(kp_val) and float(kp_val) >= 7 else ("kpi-amber" if is_finite_number(kp_val) and float(kp_val) >= 5 else "kpi-neutral")

    # 4. Ring Current Dst
    dst_src, dst_ts, dst_st = _obs_meta("dst")
    dst_val = gm.get("dst")
    dst_disp = format_number(dst_val, ".0f")
    dst_stale_txt = f" · {dst_st.title()}" if dst_st != "VALID" else ""
    dst_cls = "kpi-alert" if is_finite_number(dst_val) and float(dst_val) <= -100 else ("kpi-amber" if is_finite_number(dst_val) and float(dst_val) <= -50 else "kpi-neutral")

    # 5. Solar Wind
    sw_src, sw_ts, _ = _obs_meta("solar_wind_speed")
    sp_val = sw.get("speed")
    bz_val = sw.get("bz")
    sp_disp = format_number(sp_val, ".0f")
    bz_foot = f"{sw_ts} · Bz {format_number(bz_val, '+.1f')} nT" if is_finite_number(bz_val) else sw_ts
    sw_cls = "kpi-alert" if is_finite_number(sp_val) and float(sp_val) >= 700 else ("kpi-amber" if is_finite_number(sp_val) and float(sp_val) >= 500 else "kpi-neutral")

    # 6. Active Alerts (exact 1:1 match with Alerts & Event Feed)
    now_ref = ref_dt or parse_utc_timestamp(snap.get("generated_at")) or utcnow()
    active_flares, active_cmes, active_rbe, active_swpc, active_inc = _filter_active_feed_items(
        diag, evs, incidents, now_ref
    )
    flare_cnt = len(active_flares)
    cme_cnt = len(active_cmes)
    radio_cnt = len(active_swpc) + len(active_rbe)
    total_alerts = flare_cnt + radio_cnt + cme_cnt + len(active_inc)
    al_cls = "kpi-amber" if total_alerts > 0 else "kpi-neutral"

    cards_html = (
        f'<article class="kpi-card {xr_color}">'
        f'<div class="kpi-top"><span>Solar flares &middot; X-ray class</span><span class="kpi-icon">{_SVG_ICONS["bolt"]}</span></div>'
        f'<div class="kpi-val">{_esc(xr_cls)}</div>'
        f'<div class="kpi-foot">{_esc(xr_src)} &middot; {_esc(xr_ts)}</div></article>'

        f'<article class="kpi-card {pr_cls}">'
        f'<div class="kpi-top"><span>Proton &gt;10 MeV</span><span class="kpi-icon">{_SVG_ICONS["wave"]}</span></div>'
        f'<div class="kpi-val">{_esc(pr_disp)} <small>pfu</small></div>'
        f'<div class="kpi-foot">{_esc(pr_src)} &middot; {_esc(pr_ts)}</div></article>'

        f'<article class="kpi-card {kp_cls}">'
        f'<div class="kpi-top"><span>Magnetic activity &middot; Kp</span><span class="kpi-icon">{_SVG_ICONS["compass"]}</span></div>'
        f'<div class="kpi-val">{_esc(kp_disp)}</div>'
        f'<div class="kpi-foot">{_esc(kp_src)} &middot; {_esc(kp_ts)}</div></article>'

        f'<article class="kpi-card {dst_cls}">'
        f'<div class="kpi-top"><span>Ring current &middot; Dst</span><span class="kpi-icon">{_SVG_ICONS["ring"]}</span></div>'
        f'<div class="kpi-val">{_esc(dst_disp)} <small>nT</small></div>'
        f'<div class="kpi-foot">{_esc(dst_src)}{_esc(dst_stale_txt)} &middot; {_esc(dst_ts)}</div></article>'

        f'<article class="kpi-card {sw_cls}">'
        f'<div class="kpi-top"><span>Solar Wind</span><span class="kpi-icon">{_SVG_ICONS["wind"]}</span></div>'
        f'<div class="kpi-val">{_esc(sp_disp)} <small>km/s</small></div>'
        f'<div class="kpi-foot">{_esc(sw_src)} &middot; {_esc(bz_foot)}</div></article>'

        f'<article class="kpi-card {al_cls}">'
        f'<div class="kpi-top"><span>Active Alerts</span><span class="kpi-icon">{_SVG_ICONS["bell"]}</span></div>'
        f'<div class="kpi-val">{total_alerts}</div>'
        f'<div class="kpi-foot">{flare_cnt} {"flare" if flare_cnt == 1 else "flares"} &middot; '
        f'{cme_cnt} {"CME" if cme_cnt == 1 else "CMEs"} &middot; '
        f'{radio_cnt} {"alert" if radio_cnt == 1 else "alerts"}</div></article>'
    )

    kp_fc_pts = extra.get("kp_forecast_points") or []
    next_kp = format_number(kp_fc_pts[0].get("value"), ".1f") if kp_fc_pts else fc.get("peak_kp_display", "N/A")
    cme_arrivals = diag.get("cme_arrivals") or []
    now_dt = parse_utc_timestamp(snap.get("generated_at"))
    cme_summary = "no active Earth-directed impact"
    cme_highlight = False
    if cme_arrivals:
        scored_cmes: List[Tuple[float, Dict[str, Any]]] = []
        fallback_cmes: List[Dict[str, Any]] = []
        for c in cme_arrivals:
            if not isinstance(c, dict):
                continue
            eta_dt = parse_utc_timestamp(c.get("eta_utc"))
            if now_dt and eta_dt:
                hrs_val = (eta_dt - now_dt).total_seconds() / 3600.0
                scored_cmes.append((hrs_val, c))
            elif is_finite_number(c.get("hours_until_arrival")):
                scored_cmes.append((float(c["hours_until_arrival"]), c))
            else:
                fallback_cmes.append(c)

        upcoming_cmes = sorted((item for item in scored_cmes if item[0] >= -6.0), key=lambda x: x[0])
        past_cmes = sorted((item for item in scored_cmes if item[0] < -6.0), key=lambda x: x[0], reverse=True)
        if upcoming_cmes:
            hrs, c0 = upcoming_cmes[0]
            cme_summary = format_cme_eta_phrase(hrs, str(c0.get("eta_utc") or ""))
            if len(upcoming_cmes) > 1:
                cme_summary += f" · +{len(upcoming_cmes) - 1} more"
            cme_highlight = True
        elif past_cmes:
            hrs, _ = past_cmes[0]
            cme_summary = f"No upcoming impact (last passed {format_hours_days(abs(hrs))} ago)"
            cme_highlight = False
        elif fallback_cmes:
            cme_summary = str(fallback_cmes[0].get("eta_utc") or "")[:16] + " UTC"
            cme_highlight = True

    r_num = extra.get("r_scale") if extra.get("r_scale") is not None else 0
    s_num = extra.get("s_scale") if extra.get("s_scale") is not None else 0
    g_num = extra.get("g_scale") if extra.get("g_scale") is not None else 0
    g_day = f"G{g_num}" if is_finite_number(g_num) else "G0"
    r_day = f"R{r_num}" if is_finite_number(r_num) else "R0"
    s_day = f"S{s_num}" if is_finite_number(s_num) else "S0"

    quick_strip = (
        f'<div class="fc-strip">'
        f'<div class="fc-strip-group"><span class="fc-ic fc-ic-purple">{_SVG_ICONS["trend"]}</span>'
        f'<div><span class="fc-k">PREDICTED KP (NEXT ~1&ndash;3 H)</span><strong class="fc-v fc-v-mono">{_esc(next_kp)}</strong></div></div>'
        f'<div class="fc-strip-group"><span class="fc-ic fc-ic-amber">{_SVG_ICONS["globe"]}</span>'
        f'<div><span class="fc-k">EARTH-DIRECTED CME</span>'
        f'<strong class="fc-v {"fc-warn" if cme_highlight else ""}">{_esc(cme_summary)}</strong></div></div>'
        f'<div class="fc-strip-group"><div><span class="fc-k">NOAA R / S / G SCALES</span>'
        f'<div class="scale-pills">'
        f'<span class="scale-pill {_scale_severity_class("R", r_num)}">{_esc(r_day)}</span>'
        f'<span class="scale-pill {_scale_severity_class("S", s_num)}">{_esc(s_day)}</span>'
        f'<span class="scale-pill {_scale_severity_class("G", g_num)}">{_esc(g_day)}</span>'
        f'</div></div></div>'
        f'<div class="fc-strip-links"><a href="#provenance-panel">&#9656; Sources &amp; times</a> &nbsp; <a class="fc-link-accent" href="#forecast-outlook">Full forecast &rarr;</a></div>'
        f'</div>'
    )
    return cards_html, quick_strip


def _render_live_risk_monitor_body(
    snap: Dict[str, Any],
    diag: Dict[str, Any],
    risk_class: str,
    *,
    static_mode: bool = False,
) -> str:
    extra = diag.get("conditions_extra") or {}
    risk_raw = snap.get("risk") or {}
    comp = risk_raw.get("component_assessments") or {}
    impacts = compute_system_impacts(risk_raw)
    avail = bool(risk_raw.get("available"))
    score_num = risk_raw.get("score")
    spec_pct = max(0, min(100, round(float(score_num)))) if avail and is_finite_number(score_num) else 0
    spec_lbl = f"{float(score_num):.0f}/100" if avail and is_finite_number(score_num) else "STANDBY"

    r_num = extra.get("r_scale") if extra.get("r_scale") is not None else 0
    s_num = extra.get("s_scale") if extra.get("s_scale") is not None else 0
    g_num = extra.get("g_scale") if extra.get("g_scale") is not None else 0
    geo_eff = str(extra.get("geoeffectiveness") or "Unknown")

    bento_tiles = []
    dist_vals: List[Tuple[str, float, str]] = []
    for label, key, weight, ic_name, seg_cls, formula_hint in (
        ("X-RAY", "xray", 0.25, "bolt", "seg-amber", "Log 0.1-0.8 nm flux (B1->X10)"),
        ("PROTONS", "protons", 0.20, "wave", "seg-violet", "Log >=10 MeV flux (NOAA S-scale)"),
        ("GEOMAG", "kp", 0.30, "compass", "seg-emerald", "Linear Kp/9 x 100 (G-scale)"),
        ("SOLAR WIND", "solar_wind", 0.25, "wind", "seg-cyan", "Speed >350 km/s + southward Bz"),
    ):
        c = comp.get(key) or {}
        sc = c.get("score")
        has_sc = is_finite_number(sc)
        pct = max(0, min(100, round(float(sc)))) if has_sc else 0
        txt = f"{float(sc):.0f}" if has_sc else "N/A"
        dist_vals.append((label, float(sc) * weight if has_sc else 0.0, seg_cls))
        if not has_sc:
            raw_st = str(c.get("status") or "UNAVAILABLE").upper()
            if raw_st == "STALE":
                sev_txt = "Stale"
            elif raw_st == "INVALID":
                sev_txt = "Invalid"
            else:
                sev_txt = "Unavailable"
            pill_cls, bar_cls = "sp-stale", "unavail"
        elif pct >= 60:
            sev_txt, pill_cls, bar_cls = "High risk", "sp-x", "high"
        elif pct >= 35:
            sev_txt, pill_cls, bar_cls = "Moderate", "sp-m", "mod"
        elif pct >= 18:
            sev_txt, pill_cls, bar_cls = "Elevated", "sp-c", "elev"
        else:
            sev_txt, pill_cls, bar_cls = "Nominal", "sp-ok", "nom"
        reason_txt = str(c.get("reason") or "").strip()
        why_txt = f"{reason_txt} · {formula_hint}" if reason_txt else formula_hint
        bento_tiles.append(
            f'<div class="bento-comp-card">'
            f'<div class="bento-comp-top">'
            f'<span class="bento-comp-ic">{_SVG_ICONS[ic_name]}</span>'
            f'<div><span class="bento-comp-k">{_esc(label)} ({int(weight * 100)}%)</span>'
            f'<span class="glass-sev-pill {pill_cls}">{_esc(sev_txt)}</span></div>'
            f'</div>'
            f'<div class="bento-comp-val">{_esc(txt)}<small>{"" if not has_sc else "/100"}</small></div>'
            f'<div class="comp-track"><div class="comp-fill {bar_cls}" style="width:{pct}%"></div></div>'
            f'<div class="bento-comp-why">{_esc(why_txt)}</div>'
            f'</div>'
        )

    tot_w = sum(v for _, v, _ in dist_vals)
    if tot_w > 0.0:
        exact_pcts = [(v / tot_w) * 100.0 for _, v, _ in dist_vals]
        rounded_pcts = [round(p) for p in exact_pcts]
        diff = 100 - sum(rounded_pcts)
        if diff != 0:
            max_i = max(range(len(exact_pcts)), key=lambda i: exact_pcts[i])
            rounded_pcts[max_i] = max(0, rounded_pcts[max_i] + diff)
        dist_segs = "".join(
            f'<div class="dist-seg {seg_cls}" style="width:{round(exact_pcts[i], 1)}%" title="{_esc(lbl)} ({rounded_pcts[i]}%)"></div>'
            for i, (lbl, _v, seg_cls) in enumerate(dist_vals)
        )
        dist_legend = "".join(
            f'<span><i class="dist-dot {seg_cls}"></i>{_esc(lbl.title())} {rounded_pcts[i]}%</span>'
            for i, (lbl, _v, seg_cls) in enumerate(dist_vals)
        )
    else:
        dist_segs = "".join(
            f'<div class="dist-seg {seg_cls}" style="width:25%" title="{_esc(lbl)}"></div>'
            for lbl, _v, seg_cls in dist_vals
        )
        dist_legend = "".join(
            f'<span><i class="dist-dot {seg_cls}"></i>{_esc(lbl.title())} N/A</span>'
            for lbl, _v, seg_cls in dist_vals
        )

    obs_sc = risk_raw.get("observations_only_score")
    fc_sc = risk_raw.get("forecast_component_score")
    if avail and is_finite_number(score_num) and is_finite_number(obs_sc):
        if is_finite_number(fc_sc):
            blend_note = f"Obs {float(obs_sc):.0f}/100 (80%) + Forecast {float(fc_sc):.0f}/100 (20%) = {float(score_num):.0f}/100"
        else:
            blend_note = f"Obs {float(obs_sc):.0f}/100 (100% — forecast unavailable) = {float(score_num):.0f}/100"
    else:
        blend_note = "Fail-closed: composite withheld until all required inputs are valid & fresh"

    methodology_html = (
        '<details class="scoring-methodology">'
        '<summary>How each 0&ndash;100 score is calculated</summary>'
        '<ul>'
        '<li><strong>X-Ray (25%):</strong> Log-scaled 0.1&ndash;0.8 nm GOES irradiance, <code>clamp((log10(flux) + 7.2) &times; 24, 0, 100)</code> (B1 &rarr; ~5, X10 &rarr; 100).</li>'
        '<li><strong>Protons (20%):</strong> Background (&lt;1 pfu) = 5; elevated = <code>clamp(20 &times; log10(flux) + 15, 5, 100)</code> aligned to NOAA S1&ndash;S5.</li>'
        '<li><strong>Geomagnetic (30%):</strong> Linear planetary index <code>(Kp / 9) &times; 100</code> (Kp 3.3 &rarr; 37, Kp 5 / G1 &rarr; 56, Kp 9 / G5 &rarr; 100).</li>'
        '<li><strong>Solar Wind (25%):</strong> Bulk speed <code>min(50, (V - 350) / 11)</code> + southward IMF <code>min(50, -Bz &times; 2.5)</code> for Bz &lt; 0.</li>'
        '<li><strong>Composite Blend &amp; Fail-Closed Rule:</strong> <code>80% Observations + 20% Short-Horizon Forecast</code>. If any required feed exceeds its freshness TTL (60m X-ray/Protons/Wind, 7h Kp), its score is marked <em>Stale</em> and the composite is withheld as <code>UNAVAILABLE</code> rather than coerced to 0.</li>'
        '</ul>'
        '</details>'
    )

    impact_rows = "".join(
        f'<span class="impact-dot-item"><i class="imp-dot imp-{_esc(str(lvl).lower())}" aria-hidden="true"></i>{_esc(sys_name)}: <strong>{_esc(lvl)}</strong></span>'
        for sys_name, lvl in impacts[:6]
    )

    return (
        f'<div class="live-monitor-bar">'
        f'<span class="live-indicator"><span class="live-pulse status-{_esc(risk_class)}" aria-hidden="true"></span>LIVE TELEMETRY MONITOR</span>'
        f'<span id="live-utc-clock" class="mono-pill">UTC CLOCK</span>'
        f'<span id="live-monitor-age" class="muted">Updated --</span>'
        f'<span id="live-monitor-sync" class="muted">{"Snapshot sync (~15 min)" if static_mode else "Auto-sync active"}</span>'
        f'</div>'
        f'<div class="risk-spectrum-card">'
        f'<div class="risk-spec-head"><span>OPERATIONAL HAZARD SPECTRUM</span><strong>{_esc(spec_lbl)}</strong></div>'
        f'<div class="risk-spec-track">'
        f'<div class="risk-spec-bar"></div>'
        f'<div class="risk-spec-orb {"orb-off" if not avail else ""}" style="left:{spec_pct}%"></div>'
        f'</div>'
        f'<div class="risk-spec-ticks"><span>0</span><span>25</span><span>50</span><span>75</span><span>100</span></div>'
        f'</div>'
        f'<div class="rsg-strip">'
        f'<div class="rsg-box {_scale_severity_class("R", r_num)}"><span>Radio Blackout</span><strong>{_esc(extra.get("r_scale_label") or "R0 (None)")}</strong></div>'
        f'<div class="rsg-box {_scale_severity_class("S", s_num)}"><span>Solar Radiation</span><strong>{_esc(extra.get("s_scale_label") or "S0 (None)")}</strong></div>'
        f'<div class="rsg-box {_scale_severity_class("G", g_num)}"><span>Geomagnetic</span><strong>{_esc(extra.get("g_scale_label") or "G0 (Quiet)")}</strong></div>'
        f'<div class="rsg-box scale-0"><span>Geoeffectiveness</span><strong>{_esc(geo_eff)}</strong></div>'
        f'</div>'
        f'<div class="bento-comp-grid">{"".join(bento_tiles)}</div>'
        f'<div class="dist-bar-card">'
        f'<div class="dist-bar-head"><span>WEIGHTED THREAT CONTRIBUTION</span><span class="dist-blend-note">{_esc(blend_note)}</span></div>'
        f'<div class="dist-bar-track">{dist_segs}</div>'
        f'<div class="dist-legend">{dist_legend}</div>'
        f'{methodology_html}'
        f'</div>'
        f'<div class="live-spark-wrap">'
        f'<div class="live-spark-head"><span>24H RISK TELEMETRY TRACE</span><em>Hover curve for real value</em></div>'
        f'<div id="live-risk-sparkline" class="live-risk-sparkline"></div>'
        f'</div>'
        f'<div class="impact-status-row">{impact_rows}</div>'
    )


def _render_alerts_event_feed(
    diag: Dict[str, Any],
    evs: Dict[str, Any],
    incidents: Sequence[AlertIncident],
    *,
    ref_dt: Optional[datetime] = None,
) -> str:
    now_ref = ref_dt or utcnow()
    flares, cmes, rbe_list, swpc_dedup, incidents_list = _filter_active_feed_items(
        diag, evs, incidents, now_ref
    )
    incidents = incidents_list

    def _rbe_ts(r: Dict[str, Any]) -> Any:
        return r.get("event_time") or r.get("eventTime") or r.get("start_time")

    def _ts_epoch(val: Any) -> float:
        dt = parse_utc_timestamp(val)
        return dt.timestamp() if dt is not None else 0.0

    def _flare_rank(cls_str: str) -> Tuple[int, float]:
        s = str(cls_str or "").strip().upper()
        letter_map = {"X": 5, "M": 4, "C": 3, "B": 2, "A": 1}
        if not s:
            return 0, 0.0
        l_rank = letter_map.get(s[0], 0)
        try:
            mag = float(s[1:]) if len(s) > 1 else 0.0
        except ValueError:
            mag = 0.0
        return l_rank, mag

    all_epochs = (
        [_ts_epoch(f.get("peak_time") or f.get("begin_time")) for f in flares]
        + [_ts_epoch(a.get("issue_datetime")) for a in swpc_dedup]
        + [_ts_epoch(c.get("start_time")) for c in cmes]
        + [_ts_epoch(_rbe_ts(r)) for r in rbe_list]
    )
    ref_epoch = max(all_epochs) if all_epochs else 0.0
    recent_cutoff = max(0.0, ref_epoch - 86400.0)

    flares.sort(
        key=lambda f: (
            1 if _ts_epoch(f.get("peak_time") or f.get("begin_time")) >= recent_cutoff else 0,
            _flare_rank(f.get("class_type")) if _ts_epoch(f.get("peak_time") or f.get("begin_time")) >= recent_cutoff else (0, 0.0),
            _ts_epoch(f.get("peak_time") or f.get("begin_time")),
        ),
        reverse=True,
    )
    swpc_dedup.sort(
        key=lambda a: (
            1 if (_ts_epoch(a.get("issue_datetime")) >= recent_cutoff and str(a.get("severity") or "").upper() in ("WARNING", "EXTREME", "HIGH")) else 0,
            _ts_epoch(a.get("issue_datetime")),
        ),
        reverse=True,
    )
    rbe_list.sort(key=lambda r: _ts_epoch(_rbe_ts(r)), reverse=True)
    cmes.sort(
        key=lambda c: (
            1 if (bool(c.get("is_earth_directed")) and _ts_epoch(c.get("start_time")) >= max(0.0, ref_epoch - 72 * 3600.0)) else 0,
            _ts_epoch(c.get("start_time")),
        ),
        reverse=True,
    )
    _sev_order = {"SEVERE": 5, "HIGH": 4, "CRITICAL": 4, "MODERATE": 3, "ELEVATED": 2, "MINOR": 1}
    incidents_sorted = sorted(
        incidents,
        key=lambda inc: (
            _sev_order.get(str(inc.scientific_severity or inc.data_quality_severity or "").upper(), 0),
            _ts_epoch(inc.updated_at),
        ),
        reverse=True,
    )
    radio_total = len(swpc_dedup) + len(rbe_list)
    total_events = len(flares) + radio_total + len(cmes) + len(incidents_sorted)

    # Sentrix 10-bar vertical glowing capsule activity strip
    raw_bins = [
        len(flares),
        max(1, len(flares) // 2) if flares else 0,
        sum(1 for c in cmes if c.get("is_earth_directed")),
        len(cmes),
        len(swpc_dedup),
        len(rbe_list),
        len(incidents),
        min(8, len(flares) + len(cmes)),
        min(8, radio_total + len(cmes) // 2),
        total_events,
    ]
    max_bin = max(raw_bins + [1])
    spark_capsules = []
    for idx, val in enumerate(raw_bins):
        h_pct = max(18, min(100, round((val / max_bin) * 100))) if val > 0 else 14
        tone = "cap-red" if (idx in (2, 6) and val > 0) else ("cap-amber" if val > max_bin * 0.45 else "cap-cyan")
        spark_capsules.append(
            f'<div class="feed-cap-col"><div class="feed-cap-pill {tone}" style="height:{h_pct}%"></div></div>'
        )
    hero_strip = (
        f'<div class="feed-hero-row">'
        f'<div class="feed-hero-num"><strong>{total_events}</strong><span>events tracked</span></div>'
        f'<div class="feed-spark-bars" aria-hidden="true">{"".join(spark_capsules)}</div>'
        f'</div>'
    )

    def _feed_card(
        *,
        tone_cls: str,
        icon_cls: str,
        icon_key: str,
        pill_cls: str,
        pill_txt: str,
        heading: str,
        ts_val: Any,
        body: str,
        status_note: str = "",
    ) -> str:
        t_clean = str(ts_val or "N/A").replace("T", " ")[:16]
        if len(t_clean) >= 16 and not t_clean.endswith("Z"):
            t_clean += "Z"
        dot_html = (
            f'<div class="glass-status-dot"><i class="g-dot {icon_cls}" aria-hidden="true"></i><span>{_esc(status_note)}</span></div>'
            if status_note
            else ""
        )
        search_blob = _esc(f"{heading} {pill_txt} {body} {status_note}".lower())
        return (
            f'<article class="feed-card {tone_cls}" data-search="{search_blob}">'
            f'<div class="glass-icon-box {icon_cls}">{_SVG_ICONS[icon_key]}</div>'
            f'<div class="glass-card-main">'
            f'<div class="glass-card-title">{_esc(heading)}</div>'
            f'<p class="glass-card-desc">{_esc(body)}</p>'
            f'{dot_html}'
            f'</div>'
            f'<div class="glass-card-aside">'
            f'<time>{_esc(t_clean)}</time>'
            f'<span class="glass-sev-pill {pill_cls}">{_esc(pill_txt)}</span>'
            f'</div>'
            f'</article>'
        )

    flare_cards = []
    for f in flares[:10]:
        cls = str(f.get("class_type") or "Flare").strip()
        is_x = cls.startswith("X")
        is_m = cls.startswith("M")
        ar = f" · AR {f['active_region']}" if f.get("active_region") else ""
        loc = f" ({f['source_location']})" if f.get("source_location") else ""
        linked = f.get("linked_events") or []
        flare_cards.append(
            _feed_card(
                tone_cls="feed-sev-x" if is_x else ("feed-sev-m" if is_m else "feed-sev-c"),
                icon_cls="gi-red" if is_x else "gi-amber",
                icon_key="bolt",
                pill_cls="sp-x" if is_x else ("sp-m" if is_m else "sp-c"),
                pill_txt=cls,
                heading="X-Ray Flare",
                ts_val=f.get("peak_time") or f.get("begin_time"),
                body=f"GOES peak {cls}{loc}{ar}",
                status_note=f"Linked to {len(linked)} event(s)" if linked else "",
            )
        )
    flares_block = (
        f'<div class="feed-group" data-feed-group="flares">'
        f'<div class="feed-group-head"><span class="fg-title fg-amber">{_SVG_ICONS["bolt"]} FLARE ALERTS</span><span class="feed-count">{len(flares)}</span></div>'
        f'{"".join(flare_cards) if flare_cards else "<p class=\"muted feed-empty\">No recent flares in lookback window.</p>"}'
        f'</div>'
    )

    radio_cards = []
    for a in swpc_dedup[:8]:
        msg = _truncate_words(a.get("message") or "", 180)
        sev = str(a.get("severity") or "Advisory").upper()
        is_warn = sev in ("WARNING", "EXTREME", "HIGH")
        raw_title = str(a.get("alert_type") or "Radio Bursts")
        title = "Radio Bursts" if "radio" in raw_title.lower() or "type" in raw_title.lower() else raw_title
        radio_cards.append(
            _feed_card(
                tone_cls="feed-sev-x" if is_warn else "feed-sev-m",
                icon_cls="gi-red" if is_warn else "gi-green",
                icon_key="radio",
                pill_cls="sp-x" if is_warn else "sp-ok",
                pill_txt=sev.title(),
                heading=title,
                ts_val=a.get("issue_datetime"),
                body=msg,
                status_note="NOAA SWPC Bulletin",
            )
        )
    for r in rbe_list[:5]:
        rbe_id = str(r.get("rbe_id") or r.get("activity_id") or r.get("activityID") or "").strip()
        rbe_body = f"DONKI RBE {rbe_id} at geostationary orbit" if rbe_id else "DONKI RBE at geostationary orbit"
        radio_cards.append(
            _feed_card(
                tone_cls="feed-sev-m",
                icon_cls="gi-amber",
                icon_key="wave",
                pill_cls="sp-m",
                pill_txt="RBE",
                heading="Radiation Belt Enhancement",
                ts_val=_rbe_ts(r),
                body=rbe_body,
                status_note="GEO Electron Flux",
            )
        )
    radio_block = (
        f'<div class="feed-group" data-feed-group="alerts">'
        f'<div class="feed-group-head"><span class="fg-title fg-green">{_SVG_ICONS["radio"]} RADIO BURSTS &amp; SWPC ALERTS</span><span class="feed-count">{radio_total}</span></div>'
        f'{"".join(radio_cards) if radio_cards else "<p class=\"muted feed-empty\">No radio burst or SWPC advisories active.</p>"}'
        f'</div>'
    )

    cme_cards = []
    for c in cmes[:8]:
        earth = bool(c.get("is_earth_directed"))
        sp = format_number(c.get("speed_kms"), ".0f")
        ha = format_number(c.get("half_angle_deg"), ".0f")
        cme_cards.append(
            _feed_card(
                tone_cls="feed-sev-m" if earth else "feed-sev-c",
                icon_cls="gi-cyan" if not earth else "gi-amber",
                icon_key="orbit",
                pill_cls="sp-m" if earth else "sp-info",
                pill_txt="Earth CME" if earth else f"{sp} km/s",
                heading=f"{'Earth-Directed CME' if earth else 'Coronal Mass Ejection'} · {sp} km/s",
                ts_val=c.get("start_time"),
                body=_truncate_words(c.get("note") or c.get("activity_id") or f"Half-angle {ha} deg", 180),
                status_note=f"Half-angle {ha} deg" if c.get("half_angle_deg") else "",
            )
        )
    cmes_block = (
        f'<div class="feed-group" data-feed-group="cmes">'
        f'<div class="feed-group-head"><span class="fg-title fg-cyan">{_SVG_ICONS["orbit"]} CME &amp; SHOCK ALERTS</span><span class="feed-count">{len(cmes)}</span></div>'
        f'{"".join(cme_cards) if cme_cards else "<p class=\"muted feed-empty\">No CMEs catalogued in lookback window.</p>"}'
        f'</div>'
    )

    inc_cards = [
        _feed_card(
            tone_cls="feed-sev-x",
            icon_cls="gi-red",
            icon_key="shield",
            pill_cls="sp-x",
            pill_txt=inc.status,
            heading=inc.title,
            ts_val=inc.updated_at,
            body=inc.summary,
            status_note=f"Science: {inc.scientific_severity or 'N/A'} | Quality: {inc.data_quality_severity}",
        )
        for inc in incidents_sorted[:6]
    ]
    inc_block = (
        f'<div class="feed-group" data-feed-group="incidents">'
        f'<div class="feed-group-head"><span class="fg-title fg-red">{_SVG_ICONS["shield"]} OPERATIONAL INCIDENTS</span><span class="feed-count">{len(incidents_sorted)}</span></div>'
        f'{"".join(inc_cards) if inc_cards else "<p class=\"muted feed-empty\">No active operational incidents.</p>"}'
        f'</div>'
    )

    search_and_tabs = (
        f'<div class="feed-search-wrap">'
        f'{_SVG_ICONS["search"]}'
        f'<input id="feed-search-input" type="search" placeholder="Search flares, CMEs, alerts..." aria-label="Search alerts and event feed">'
        f'</div>'
        f'<div class="feed-toolbar">'
        f'<div class="feed-filters" role="group" aria-label="Filter alert feed">'
        f'<button type="button" class="feed-filter-btn active" data-feed-filter="all">All ({total_events})</button>'
        f'<button type="button" class="feed-filter-btn" data-feed-filter="flares">Flares ({len(flares)})</button>'
        f'<button type="button" class="feed-filter-btn" data-feed-filter="alerts">Radio ({radio_total})</button>'
        f'<button type="button" class="feed-filter-btn" data-feed-filter="cmes">CMEs ({len(cmes)})</button>'
        f'<button type="button" class="feed-filter-btn" data-feed-filter="incidents">Incidents ({len(incidents_sorted)})</button>'
        f'</div>'
        f'</div>'
    )

    return search_and_tabs + hero_strip + f'<div class="feed-scroll">{flares_block}{radio_block}{cmes_block}{inc_block}</div>'


def _build_cme_ecliptic_payload(snap: Dict[str, Any], diag: Dict[str, Any], evs: Dict[str, Any]) -> Dict[str, Any]:
    """Build compact ecliptic propagation & HUXt ambient wind payload for the top-view CME canvas."""
    conds = snap.get("conditions") or {}
    sw = conds.get("solar_wind") or {}
    huxt = diag.get("huxt_solar_wind") or {}
    stereo = diag.get("stereo_geometry") or {}
    raw_ev = evs.get("events") or {}

    ambient_w = (
        huxt.get("mean_ambient_wind_kms")
        if is_finite_number(huxt.get("mean_ambient_wind_kms"))
        else (sw.get("speed") if is_finite_number(sw.get("speed")) else 400.0)
    )
    merged: Dict[str, Dict[str, Any]] = {}
    for c in (diag.get("cme_arrivals") or ()):
        if not isinstance(c, dict) or not c.get("start_time"):
            continue
        cid = str(c.get("activity_id") or c.get("start_time"))
        merged[cid] = {
            "activity_id": cid,
            "start_time": c.get("start_time"),
            "v0_kms": float(c["speed_kms"]) if is_finite_number(c.get("speed_kms")) else 450.0,
            "half_angle_deg": float(c["half_angle_deg"]) if is_finite_number(c.get("half_angle_deg")) else 30.0,
            "longitude_deg": float(c["longitude_deg"]) if is_finite_number(c.get("longitude_deg")) else 0.0,
            "latitude_deg": float(c["latitude_deg"]) if is_finite_number(c.get("latitude_deg")) else 0.0,
            "is_earth_directed": True,
            "gamma_km_inv": 0.2e-7,
            "eta_utc": c.get("eta_utc"),
            "uncertainty_hours": float(c["uncertainty_hours"]) if is_finite_number(c.get("uncertainty_hours")) else None,
            "method": c.get("method") or "Drag-based screening estimate",
        }
    for c in (raw_ev.get("cmes") or ()):
        if not isinstance(c, dict) or not c.get("start_time"):
            continue
        cid = str(c.get("activity_id") or c.get("start_time"))
        if cid in merged:
            if is_finite_number(c.get("half_angle_deg")):
                merged[cid]["half_angle_deg"] = float(c["half_angle_deg"])
            if is_finite_number(c.get("longitude_deg")):
                merged[cid]["longitude_deg"] = float(c["longitude_deg"])
            if is_finite_number(c.get("latitude_deg")):
                merged[cid]["latitude_deg"] = float(c["latitude_deg"])
        elif len(merged) < 10:
            merged[cid] = {
                "activity_id": cid,
                "start_time": c.get("start_time"),
                "v0_kms": float(c["speed_kms"]) if is_finite_number(c.get("speed_kms")) else 400.0,
                "half_angle_deg": float(c["half_angle_deg"]) if is_finite_number(c.get("half_angle_deg")) else 24.0,
                "longitude_deg": float(c["longitude_deg"]) if is_finite_number(c.get("longitude_deg")) else 0.0,
                "latitude_deg": float(c.get("latitude_deg")) if is_finite_number(c.get("latitude_deg")) else 0.0,
                "is_earth_directed": bool(c.get("is_earth_directed")),
                "gamma_km_inv": 0.2e-7,
                "eta_utc": c.get("estimated_arrival"),
                "uncertainty_hours": None,
                "method": "Catalogued CME",
            }
    cmes_out = sorted(merged.values(), key=lambda x: str(x.get("start_time") or ""))[-8:]

    mp = diag.get("magnetopause") or {}
    sw_sp = float(sw["speed"]) if is_finite_number(sw.get("speed")) else None
    sw_den = float(sw["density"]) if is_finite_number(sw.get("density")) else None
    sw_bz = float(sw["bz"]) if is_finite_number(sw.get("bz")) else None
    pdyn = (
        float(mp["dynamic_pressure_npa"])
        if is_finite_number(mp.get("dynamic_pressure_npa"))
        else (round(1.6726e-6 * sw_den * sw_sp * sw_sp, 3) if (sw_sp is not None and sw_den is not None) else None)
    )
    mp_payload = {
        "standoff_re": round(float(mp["standoff_re"]), 2) if is_finite_number(mp.get("standoff_re")) else None,
        "geosynchronous_compression": bool(mp.get("geosynchronous_compression")),
        "bz_nt": round(sw_bz, 2) if sw_bz is not None else None,
        "speed_kms": round(sw_sp, 1) if sw_sp is not None else None,
        "density_cm3": round(sw_den, 2) if sw_den is not None else None,
        "pdyn_npa": round(pdyn, 3) if pdyn is not None else None,
    }

    spark = snap.get("l1_sparkline") or {}
    raw_bz = list(spark.get("bz") or ())
    if not raw_bz:
        raw_bz = list(((diag.get("chart_series") or {}).get("solar_wind_stack") or {}).get("bz") or ())
    finite_bz = [round(float(v), 2) for v in raw_bz if is_finite_number(v)]
    if len(finite_bz) > 24:
        step_bz = len(finite_bz) / 24.0
        wake_bz = [finite_bz[min(len(finite_bz) - 1, int(i * step_bz))] for i in range(24)]
    else:
        wake_bz = finite_bz

    return {
        "reference_time_utc": snap.get("generated_at"),
        "ambient_wind_kms": round(float(ambient_w), 1),
        "stereo_a_lon_deg": float(stereo["separation_deg"]) if is_finite_number(stereo.get("separation_deg")) else -25.0,
        "huxt_available": bool(huxt.get("available")),
        "huxt_ecliptic_ring_speeds_kms": list(huxt.get("ecliptic_ring_speeds_kms") or ()),
        "huxt_forecast_series": list(huxt.get("forecast_series") or ()),
        "huxt_cme_arrivals": list(huxt.get("cme_arrivals_huxt") or ()),
        "solar_mach": diag.get("solar_mach") or {},
        "magnetopause": mp_payload,
        "l1_bz_wake": wake_bz,
        "cmes": cmes_out,
    }


def _extract_embedded_chart_data(snap: Dict[str, Any], diag: Dict[str, Any], evs: Dict[str, Any]) -> Dict[str, Any]:
    existing = diag.get("chart_series") or (snap.get("diagnostics") or {}).get("chart_series")
    if isinstance(existing, dict) and existing:
        return existing

    timeline = snap.get("timeline") or []
    hist_tl = [r for r in timeline if r.get("kind", "historical") == "historical"]
    fc_tl = [r for r in timeline if r.get("kind") == "forecast"]

    def _row(r: Dict[str, Any]) -> Dict[str, Any]:
        c = r.get("components") or {}
        return {
            "t": r.get("timestamp"),
            "composite": r.get("overall_risk"),
            "xray": c.get("xray"),
            "protons": c.get("protons"),
            "geomagnetic": c.get("geomagnetic"),
            "solar_wind": c.get("solar_wind"),
        }

    risk_raw = snap.get("risk") or {}
    comp = risk_raw.get("component_assessments") or {}
    raw_ev = evs.get("events") or {}
    counts = {"A": 0, "B": 0, "C": 0, "M": 0, "X": 0}
    for f in raw_ev.get("flares") or ():
        if isinstance(f, dict):
            cls = str(f.get("class_type") or "").strip().upper()
            if cls and cls[0] in counts:
                counts[cls[0]] += 1

    return {
        "risk_timeline": {"historical": [_row(r) for r in hist_tl], "forecast": [_row(r) for r in fc_tl]},
        "risk_trend": {"points": [_row(r) for r in hist_tl[-48:]], "trend": diag.get("risk_trend_24h") or {}},
        "overview": {
            "flare_counts": counts,
            "components": [
                {"name": "X-ray", "key": "xray", "score": (comp.get("xray") or {}).get("score"), "weight": 0.25},
                {"name": "Protons", "key": "protons", "score": (comp.get("protons") or {}).get("score"), "weight": 0.20},
                {"name": "Geomagnetic", "key": "kp", "score": (comp.get("kp") or {}).get("score"), "weight": 0.30},
                {"name": "Solar wind", "key": "solar_wind", "score": (comp.get("solar_wind") or {}).get("score"), "weight": 0.25},
            ],
            "overall": risk_raw.get("score"),
            "obs_only": risk_raw.get("observations_only_score"),
            "forecast": risk_raw.get("forecast_component_score"),
            "level": str(risk_raw.get("level") or "UNAVAILABLE"),
        },
    }


def _render_events_section(snap: Dict[str, Any], diag: Dict[str, Any]) -> str:
    ref_dt = parse_utc_timestamp(snap.get("generated_at")) or utcnow()
    evs = build_events_section(snap)
    raw = evs["events"]
    cme_arrivals_raw = [
        c for c in (diag.get("cme_arrivals") or ())
        if isinstance(c, dict)
        and not (is_finite_number(c.get("hours_until_arrival")) and float(c["hours_until_arrival"]) < -EVENT_PASSED_CUTOFF_HOURS)
    ]
    active_arrival_ids = {
        str(c.get("activity_id") or "").strip()
        for c in cme_arrivals_raw
        if c.get("activity_id")
    }
    summary_cards = (
        '<div class="events-summary-grid">'
        f'<div class="card"><h3>Solar Flares</h3><div class="card-value">{evs["flare_count"]}</div></div>'
        f'<div class="card"><h3>CMEs / Analyses</h3><div class="card-value">{evs["cme_count"]} / {len(raw.get("cme_analyses") or [])}</div></div>'
        f'<div class="card"><h3>Storms (GST) / HSS</h3><div class="card-value">{evs["storm_count"]} / {len(raw.get("hss") or [])}</div></div>'
        f'<div class="card"><h3>Shocks / SEPs / MPC / RBE</h3><div class="card-value">{evs["shock_count"]} / {evs["sep_count"]} / {len(raw.get("mpc") or [])} / {len(raw.get("rbe") or [])}</div></div>'
        "</div>"
    )

    cme_arrivals = sorted(
        cme_arrivals_raw,
        key=lambda c: (
            0 if (is_finite_number(c.get("hours_until_arrival")) and float(c["hours_until_arrival"]) >= -6.0) else 1,
            float(c["hours_until_arrival"]) if (is_finite_number(c.get("hours_until_arrival")) and float(c["hours_until_arrival"]) >= -6.0) else -float(c.get("hours_until_arrival") or -9999.0),
        ),
    )
    cme_cards_html = ""
    if cme_arrivals:
        cards = []
        for idx, c in enumerate(cme_arrivals[:6], 1):
            geom_sp = (
                c.get("geometry_speed_estimate_kms")
                if is_finite_number(c.get("geometry_speed_estimate_kms"))
                else c.get("v_3d_deprojected_kms")
            )
            v_geom = f"{format_number(geom_sp, '.0f')} km/s" if is_finite_number(geom_sp) else "N/A"
            h_until = c.get("hours_until_arrival")
            status_str = format_cme_eta_phrase(float(h_until), str(c.get("eta_utc") or "")) if is_finite_number(h_until) else "N/A"
            cards.append(
                f'<article class="card"><h3>Earth-Directed CME {idx}</h3>'
                f'<dl class="meta-grid">'
                f'<dt>Status / ETA</dt><dd><strong>{_esc(status_str)}</strong></dd>'
                f'<dt>Launch</dt><dd>{_esc(str(c.get("start_time") or "N/A")[:16])} UTC</dd>'
                f'<dt>POS Speed</dt><dd>{_esc(format_number(c.get("speed_kms"), ".0f"))} km/s</dd>'
                f'<dt>Geometry-based speed estimate</dt><dd>{_esc(v_geom)}</dd>'
                f'<dt>ETA Window</dt><dd>{_esc(str(c.get("lower_utc") or "")[:16])} .. {_esc(str(c.get("upper_utc") or "")[:16])}</dd>'
                f'<dt>Method</dt><dd>{_esc(c.get("method") or "Screening")}</dd>'
                f'</dl></article>'
            )
        cme_cards_html = f'<h3>Earth-Directed CME Arrival Screening</h3><div class="cards-grid">{"".join(cards)}</div>'

    regions = (diag.get("conditions_extra") or {}).get("active_regions") or []
    ar_html = ""
    if regions:
        def _ar_row(r: Dict[str, Any]) -> str:
            area_txt = f"{format_number(r.get('area'), '.0f')} msh" if is_finite_number(r.get("area")) else "—"
            mag_raw = str(r.get("mag_class") or "").strip()
            comp_raw = str(r.get("complexity") or "").strip()
            mag_txt = f"{mag_raw} ({comp_raw})" if mag_raw else "Unclassified"
            p_c = format_percent(r.get("c_flare_probability")) if is_finite_number(r.get("c_flare_probability")) else "—"
            p_m = format_percent(r.get("m_flare_probability")) if is_finite_number(r.get("m_flare_probability")) else "—"
            p_x = format_percent(r.get("x_flare_probability")) if is_finite_number(r.get("x_flare_probability")) else "—"
            return (
                f"<tr><td>AR {_esc(r.get('region'))}</td><td>{_esc(r.get('location') or '—')}</td>"
                f"<td>{_esc(area_txt)}</td><td>{_esc(mag_txt)}</td>"
                f"<td>{_esc(p_c)} / {_esc(p_m)} / {_esc(p_x)}</td></tr>"
            )
        ar_rows = "".join(_ar_row(r) for r in regions[:8])
        ar_disc_list = diag.get("active_region_disc") or []
        ar_disc_widget = (
            '<div id="ar-disc-card" class="ar-disc-layout">'
            '<div class="ar-disc-canvas-box">'
            '<div class="ar-disc-toolbar">'
            '<strong>2D Heliographic AR Disc</strong>'
            '<div class="ar-disc-btns">'
            '<button id="ar-disc-grid-toggle" type="button" class="btn-pill" aria-pressed="true">Grid</button>'
            '<button id="ar-disc-labels-toggle" type="button" class="btn-pill" aria-pressed="true">Labels</button>'
            '</div></div>'
            '<canvas id="ar-disc-canvas" width="280" height="280" aria-label="2D heliographic active region solar disc"></canvas>'
            '</div>'
            '<div id="ar-disc-detail" class="card ar-disc-detail"></div>'
            '</div>'
            if ar_disc_list
            else ""
        )
        ar_html = (
            '<h3>NOAA Active Regions &amp; Solar Disc Map</h3>'
            f'{ar_disc_widget}'
            '<div class="table-wrap"><table class="events-table"><thead><tr>'
            '<th>Region</th><th>Location</th><th>Area</th><th>Magnetic Class</th><th>24h C / M / X Prob</th>'
            f'</tr></thead><tbody>{ar_rows}</tbody></table></div>'
        )

    rows_html: List[str] = []
    sorted_flares = sorted(
        [
            f for f in (raw.get("flares") or ())
            if isinstance(f, dict) and _is_within_passed_window(f.get("end_time") or f.get("peak_time") or f.get("begin_time"), ref_dt)
        ],
        key=lambda f: (parse_utc_timestamp(f.get("peak_time") or f.get("begin_time")).timestamp() if parse_utc_timestamp(f.get("peak_time") or f.get("begin_time")) else 0.0),
        reverse=True,
    )
    for f in sorted_flares[:5]:
        rows_html.append(
            f"<tr><td>Flare</td><td>{_esc(f.get('peak_time') or f.get('begin_time') or 'N/A')}</td>"
            f"<td><strong>{_esc(f.get('class_type') or 'Flare')}</strong></td>"
            f"<td>{_esc(f.get('source_location') or '')} AR {_esc(f.get('active_region') or '-')}</td></tr>"
        )
    sorted_cmes = sorted(
        [
            c for c in (raw.get("cmes") or ())
            if isinstance(c, dict) and (
                _is_within_passed_window(c.get("start_time"), ref_dt)
                or (bool(c.get("is_earth_directed")) and str(c.get("activity_id") or "").strip() in active_arrival_ids)
            )
        ],
        key=lambda c: (parse_utc_timestamp(c.get("start_time")).timestamp() if parse_utc_timestamp(c.get("start_time")) else 0.0),
        reverse=True,
    )
    for c in sorted_cmes[:8]:
        earth = "Earth-Directed" if c.get("is_earth_directed") else "Off-Axis"
        sp = format_number(c.get("speed_kms"), ".0f")
        note_html = _format_expandable_text(c.get("note") or c.get("activity_id") or "", preview_chars=320)
        rows_html.append(
            f"<tr><td>CME</td><td>{_esc(c.get('start_time') or 'N/A')}</td>"
            f"<td><strong>{sp} km/s</strong> ({_esc(earth)})</td>"
            f"<td>{note_html}</td></tr>"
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
    *,
    asset_prefix: str = "",
) -> str:
    sci = snap.get("science_context") or {}
    sunpy_info = sci.get("sunpy") or {}
    if sunpy_info:
        raw_ver = sunpy_info.get("sunpy_version")
        sunpy_ver = f"v{_esc(raw_ver)}" if raw_ver else "Not installed"
        fits_n = int(sunpy_info.get("fits_rendered_count") or 0)
        jp2_n = int(sunpy_info.get("helioviewer_jp2_count") or 0)
        sdo_fb_n = int(sunpy_info.get("sdo_fallback_count") or 0)
        ql_n = int(sunpy_info.get("quicklook_count") or 0)
        jsoc_state = "configured" if sunpy_info.get("jsoc_email_configured") else "unset"
        jp2_html = f' | <strong>Helioviewer JP2 Maps:</strong> {jp2_n}' if jp2_n > 0 else ""
        sdo_fb_html = f' | <strong>SDO Direct Fallback:</strong> {sdo_fb_n}' if sdo_fb_n > 0 else ""
        err_html = f' | <strong>Status:</strong> {_esc(sunpy_info["error"])}' if sunpy_info.get("error") else ""
        banner = (
            f'<div class="sunpy-summary"><strong>SunPy Engine:</strong> {sunpy_ver} '
            f'| <strong>VSO/JSOC FITS Rendered:</strong> {fits_n}'
            f'{jp2_html}'
            f'{sdo_fb_html} '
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
        '<button type="button" class="filter-btn" data-filter="solo">Solar Orbiter</button>'
        '<button type="button" class="filter-btn" data-filter="aurora">Aurora</button>'
        '<button type="button" class="filter-btn" data-filter="synoptic">Synoptic</button>'
        '<button type="button" class="filter-btn" data-filter="suvi">GOES SUVI</button>'
        '<button type="button" class="filter-btn" data-filter="goes">GOES T/EM</button>'
        '<button type="button" class="filter-btn" data-filter="terrestrial">Terrestrial (GIC / D-RAP)</button>'
        '<button type="button" class="filter-btn" data-filter="lyra">LYRA</button>'
        '<button type="button" class="filter-btn" data-filter="psp">PSP</button>'
        '</div>'
    )

    by_key_img = {p.key: p for p in imagery_plates}
    deck_groups = [
        ("SDO/AIA Wavelengths", [
            ("193 A", "sdo_aia_193"), ("171 A", "sdo_aia_171"), ("304 A", "sdo_aia_304"), ("131 A", "sdo_aia_131"),
        ]),
        ("Coronagraphs (CME Viewpoints)", [
            ("C2+C3", "lasco_c2_c3_composite"), ("C2 Diff", "lasco_c2_diff"), ("C2", "lasco_c2"), ("C3", "lasco_c3"), ("CCOR-1", "goes_ccor1"), ("COR2", "stereo_a_cor2"),
        ]),
        ("Solar Orbiter EUI", [
            ("174 A", "solo_eui_fsi174"), ("304 A", "solo_eui_fsi304"),
        ]),
        ("Aurora & Terrestrial Impacts", [
            ("OVATION N", "ovation_north"), ("OVATION S", "ovation_south"), ("Geoelectric", "geoelectric_us"), ("Egypt GIC", "geoelectric_egypt"), ("D-RAP HF", "drap_hf"),
        ]),
    ]
    deck_cards: List[str] = []
    for grp_title, tabs in deck_groups:
        avail_tabs = [(lbl, by_key_img[k]) for lbl, k in tabs if k in by_key_img]
        if not avail_tabs:
            continue
        first_lbl, first_p = avail_tabs[0]
        tab_btns = "".join(
            f'<button type="button" class="deck-tab-btn{" active" if idx == 0 else ""}" '
            f'data-deck-target="{_esc(p.key)}" '
            f'data-src="{_esc(asset_prefix + p.relative_path)}" '
            f'data-title="{_esc(p.title)}" '
            f'data-meta="Obs: {_esc(p.observation_time_utc or "N/A")} | Source: {_esc(p.source or "Observatory")}" '
            f'data-caption="{_esc(p.caption or "")}" '
            f'aria-pressed="{"true" if idx == 0 else "false"}">{_esc(lbl)}</button>'
            for idx, (lbl, p) in enumerate(avail_tabs)
        )
        deck_cards.append(
            f'<article class="card deck-card">'
            f'<div class="deck-card-head"><h3>{_esc(grp_title)}</h3><div class="deck-tabs">{tab_btns}</div></div>'
            f'<div class="deck-img-wrap"><img class="deck-img" src="{_esc(asset_prefix + first_p.relative_path)}" alt="{_esc(first_p.title)}" loading="lazy"></div>'
            f'<div class="deck-foot">'
            f'<strong class="deck-title">{_esc(first_p.title)}</strong>'
            f'<div class="muted deck-meta">Obs: {_esc(first_p.observation_time_utc or "N/A")} | Source: {_esc(first_p.source or "Observatory")}</div>'
            f'<p class="muted deck-caption">{_esc(first_p.caption or "")}</p>'
            f'<button type="button" class="btn-pill open-image deck-open-btn" '
            f'data-src="{_esc(asset_prefix + first_p.relative_path)}" data-title="{_esc(first_p.title)}" '
            f'data-meta="Obs: {_esc(first_p.observation_time_utc or "N/A")} | Source: {_esc(first_p.source or "Observatory")}">Enlarge</button>'
            f'</div></article>'
        )
    deck_html = f'<div id="imagery-tabbed-deck" class="imagery-deck-grid">{"".join(deck_cards)}</div>' if deck_cards else ""
    cards = (
        f'<div class="plates-grid imagery-grid">{"".join(_render_plate_card(p, i, has_interactive=False) for i, p in enumerate(imagery_plates, 1))}</div>'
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
    return banner + filter_bar + deck_html + cards + unavail_html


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
    rebuild_workflow_url: Optional[str] = None,
    publication_id: Optional[str] = None,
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
            units=_esc("" if str(c["units"]) == "dimensionless_0_9" else c["units"]),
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
        help_provenance=_help_btn("provenance", "Operational Provenance & Completeness"),
    )

    banner_cls = "valid" if qual["overall_status"] == "VALID" else ("stale" if qual["overall_status"] == "DEGRADED" else "unavailable")
    banner_icon = (
        _SVG_ICONS["check_circle"]
        if banner_cls == "valid"
        else (_SVG_ICONS["alert_triangle"] if banner_cls == "stale" else _SVG_ICONS["x_circle"])
    )
    banner_msg = (
        "All required operational telemetry feeds are valid and fresh."
        if qual["required_ready"]
        else f"Required inputs missing, stale, or invalid ({qual['missing_summary']}). Composite risk is withheld (fail-closed) rather than coerced to 0 — see Data Freshness below or click Force Refresh."
    )
    banner_html = banner_tpl.format(
        banner_class=_esc(banner_cls),
        banner_icon=banner_icon,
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
        spread_txt = (
            "Ensemble spread reflects model disagreement (diagnostic context)"
            if str(fc["spread_interpretation"]) == "member_disagreement_diagnostic_only"
            else str(fc["spread_interpretation"])
        )
        fc_items.append(
            f'<div class="card status-valid"><h3>Operational Dst Nowcast Ensemble</h3>'
            f'<p>Issued: {_esc(_fmt_short_utc(fc["nowcast_issued_at"]))} | L1: {_esc(fc["nowcast_selected_l1"])}</p>'
            f'<ul>{rows}</ul><small>Spread interpretation: {_esc(spread_txt)}</small></div>'
        )
    else:
        fc_items.append(
            '<div class="card status-unavailable"><h3>Operational Dst Nowcast</h3>'
            '<span class="badge">Insufficient evidence</span><p>Insufficient aligned archive for nowcast.</p></div>'
        )

    fc_audit = diag.get("forecast_audit") or {}
    if fc_audit.get("available"):
        obs_fl = fc_audit.get("observed_flares_24h") or {}
        p1d = fc_audit.get("forecast_prob_1d") or {}
        fc_items.append(
            f'<div class="card"><h3>24h Forecast vs. Observed Audit</h3>'
            f'<p><strong>{_esc(fc_audit.get("summary"))}</strong></p>'
            f'<p class="muted">24h Observed Flares: {int(obs_fl.get("C", 0))}C / {int(obs_fl.get("M", 0))}M / {int(obs_fl.get("X", 0))}X | '
            f'NOAA 1d Prob: C {_esc(format_percent(p1d.get("c")))} / M {_esc(format_percent(p1d.get("m")))} / X {_esc(format_percent(p1d.get("x")))}</p></div>'
        )

    mp = diag["magnetopause"]
    aur = diag["auroral"]
    coup = diag["coupling"]
    phys_nc = diag.get("physics_nowcast") or {}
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
    ref_dt = parse_utc_timestamp(snap.get("generated_at")) or utcnow()
    sci_ctx = diag.get("science_context") or {}
    hek_sum = sci_ctx.get("hek_summary") or {}
    hek_counts = hek_sum.get("counts") or {}
    hek_fl = sci_ctx.get("hek_flares") or {}
    hek_fl_count = hek_counts.get("FL", hek_fl.get("count", 0))
    hek_ar_count = hek_counts.get("AR", 0)
    hek_ch_count = hek_counts.get("CH", 0)
    sharp_ctx = sci_ctx.get("hmi_sharp") or {}
    solo_mag_ctx = sci_ctx.get("solo_cdaweb_mag") or {}
    goes_tem_ctx = sci_ctx.get("goes_xrs_tem") or {}
    reproj_ctx = sci_ctx.get("hmi_reprojection") or {}
    lytaf_ctx = (sci_ctx.get("lyra") or {}).get("lytaf") or {}
    flare_hist = summarize_flare_history((evs.get("events") or {}).get("flares") or (), reference_time=ref_dt)
    radio_bursts = ((diag.get("conditions_extra") or {}).get("swpc_alerts") or {}).get("radio_bursts") or {}
    if sharp_ctx.get("available"):
        sharp_parts = [f"HARP {sharp_ctx.get('harpnum')} (NOAA {sharp_ctx.get('noaa_ars') or 'N/A'})"]
        if sharp_ctx.get("meanjzh") is not None:
            sharp_parts.append(f"Jzh {format_number(sharp_ctx.get('meanjzh'), '.3f')}")
        if sharp_ctx.get("r_value") is not None:
            sharp_parts.append(f"R {format_number(sharp_ctx.get('r_value'), '.2f')}")
        pil_diag = sharp_ctx.get("pil_diagnostics") or {}
        if pil_diag.get("available") and pil_diag.get("pil_length_mm") is not None:
            sharp_parts.append(f"PIL {format_number(pil_diag.get('pil_length_mm'), '.1f')} Mm")
        sharp_line = " | ".join(sharp_parts)
    else:
        sharp_line = "Unavailable / JSOC pending"
    flare_hist_line = (
        f"{flare_hist['m_count_24h']}M / {flare_hist['x_count_24h']}X "
        f"(CFI {format_number(flare_hist['cumulative_flare_index_24h'], '.1f')})"
    )
    rb_flags = []
    if radio_bursts.get("type_ii_active"):
        rb_flags.append(f"Type-II ({radio_bursts.get('type_ii_count', 1)})")
    if radio_bursts.get("type_iii_active"):
        rb_flags.append(f"Type-III ({radio_bursts.get('type_iii_count', 1)})")
    radio_burst_line = ", ".join(rb_flags) if rb_flags else "None active (24h)"
    prop_nc = phys_nc.get("propagation") or {}
    drv_nc = phys_nc.get("driving_family") or {}
    assets_nc = phys_nc.get("asset_watches") or {}
    l1_obs_str = str(prop_nc.get("observed_at_l1_utc") or "Unavailable")[:19].replace("T", " ")
    arr_str = (
        f"{str(prop_nc.get('estimated_arrival_utc'))[:19].replace('T', ' ')} (~{prop_nc.get('lead_time_minutes')} min)"
        if prop_nc.get("estimated_arrival_utc")
        else "Suppressed (stale/unavailable)"
    )
    drv_avg_str = (
        f"5m {format_number(drv_nc.get('avg_5m'), '.0f')} / 15m {format_number(drv_nc.get('avg_15m'), '.0f')} / 60m {format_number(drv_nc.get('avg_60m'), '.0f')} ({drv_nc.get('trend', 'unknown')})"
        if drv_nc.get("available")
        else "Unavailable"
    )
    geo_watch_st = (assets_nc.get("geo_satellites") or {}).get("status", "UNKNOWN")
    grid_watch_st = (assets_nc.get("power_grids_pipelines") or {}).get("status", "UNKNOWN")
    hf_watch_st = (assets_nc.get("hf_aviation_radiation") or {}).get("status", "UNKNOWN")
    solo_line = (
        f"|B| med {format_number(solo_mag_ctx.get('median_bt_nt'), '.1f')} nT (max {format_number(solo_mag_ctx.get('max_bt_nt'), '.1f')} nT)"
        if solo_mag_ctx.get("available")
        else "Unavailable / offline"
    )
    if goes_tem_ctx.get("available"):
        peak_em = goes_tem_ctx.get("peak_emission_measure_cm3")
        em_txt = f"{float(peak_em):.2e}" if isinstance(peak_em, (int, float)) else "N/A"
        goes_tem_line = f"Peak T {format_number(goes_tem_ctx.get('peak_temperature_mk'), '.1f')} MK / EM {em_txt} cm^-3"
    else:
        goes_tem_line = "Quiet / below C1.0 threshold"
    reproj_line = (
        f"{' + '.join(reproj_ctx.get('projection_codes') or ['CEA/ARC'])} ({reproj_ctx.get('rotation_model', 'rigid')})"
        if reproj_ctx.get("available")
        else "Pending HMI FITS"
    )
    lytaf_line = (
        f"{int(lytaf_ctx.get('event_count') or 0)} artifact event(s)"
        if lytaf_ctx.get("available")
        else "Unavailable"
    )

    huxt_ctx = diag.get("huxt_solar_wind") or {}
    if huxt_ctx.get("available"):
        fc_by_h = {int(pt["lead_hours"]): pt["speed_kms"] for pt in (huxt_ctx.get("forecast_series") or ()) if isinstance(pt, dict) and "lead_hours" in pt}
        huxt_line = (
            f"+24h {format_number(fc_by_h.get(24), '.0f')} / +48h {format_number(fc_by_h.get(48), '.0f')} / "
            f"+72h {format_number(fc_by_h.get(72), '.0f')} km/s"
        )
        huxt_arrs = [a for a in (huxt_ctx.get("cme_arrivals_huxt") or ()) if isinstance(a, dict)]
        huxt_cme_str = ""
        if huxt_arrs:
            first_arr = huxt_arrs[0]
            huxt_cme_str = (
                f" | ConeCME arrival: {format_number(first_arr.get('lead_hours'), '+.0f')}h "
                f"({format_number(first_arr.get('huxt_peak_speed_kms'), '.0f')} km/s)"
            )
        huxt_meta = (
            f"Ambient mean: {format_number(huxt_ctx.get('mean_ambient_wind_kms'), '.0f')} km/s | "
            f"SIR/CIR steepening: {'YES' if huxt_ctx.get('stream_interaction_detected') else 'NO'}"
            f"{huxt_cme_str}"
        )
    else:
        huxt_line = "Unavailable"
        huxt_meta = str(huxt_ctx.get("reason") or "Awaiting L1 solar wind observations")

    mach_ctx = diag.get("solar_mach") or {}
    if mach_ctx.get("available"):
        e_foot = mach_ctx.get("earth_footpoint_lon_deg")
        e_foot_str = (
            f"W{abs(float(e_foot)):.1f}°" if is_finite_number(e_foot) and float(e_foot) >= 0
            else (f"E{abs(float(e_foot)):.1f}°" if is_finite_number(e_foot) else "N/A")
        )
        conn_str = str(mach_ctx.get("earth_sep_connectivity") or "NO_ACTIVE_SOURCE").replace("_", " ")
        ref_lbl = mach_ctx.get("reference_source_label")
        dphi = mach_ctx.get("earth_delta_phi_deg")
        if ref_lbl and is_finite_number(dphi):
            mach_line = f"Earth Footpoint: {e_foot_str} · {conn_str}"
            mach_sub = f"Target: {ref_lbl} (Δφ {float(dphi):+.1f}°) | V_sw: {format_number(mach_ctx.get('solar_wind_speed_kms'), '.0f')} km/s"
        else:
            mach_line = f"Earth Footpoint: {e_foot_str} · {conn_str}"
            mach_sub = f"V_sw: {format_number(mach_ctx.get('solar_wind_speed_kms'), '.0f')} km/s"
        sc_parts = []
        for sc in (mach_ctx.get("spacecraft") or ()):
            if not isinstance(sc, dict) or sc.get("id") == "Earth":
                continue
            fl = sc.get("footpoint_lon_deg")
            fl_s = f"W{abs(float(fl)):.0f}°" if is_finite_number(fl) and float(fl) >= 0 else (f"E{abs(float(fl)):.0f}°" if is_finite_number(fl) else "?")
            sc_parts.append(f"{sc.get('id', '?')} {format_number(sc.get('r_au'), '.2f')}AU→{fl_s}")
        mach_bodies = " | ".join(sc_parts)
    else:
        mach_line = "Unavailable"
        mach_sub = "Awaiting Parker-spiral connectivity screening"
        mach_bodies = ""

    geo_el = diag.get("geo_electrons") or {}
    if geo_el.get("available"):
        geo_el_val = f"{format_number(geo_el.get('flux_2mev_pfu'), '.0f')} pfu"
        geo_el_meta = (
            f"24h Peak: {format_number(geo_el.get('max_24h_pfu'), '.0f')} pfu | "
            f"Level: {geo_el.get('charging_level', 'NOMINAL')} (GOES-{geo_el.get('satellite', '?')})"
        )
    else:
        geo_el_val = "Unavailable"
        geo_el_meta = "GOES >=2 MeV electron feed unavailable (context-only)."

    eg_ctx = sci_ctx.get("egypt_geoelectric") or {}
    if eg_ctx.get("available"):
        eg_provs = eg_ctx.get("provinces") or {}
        eg_sh = format_number((eg_provs.get("arabian_nubian_shield") or {}).get("latest_e_mv_km"), ".2f")
        eg_nv = format_number((eg_provs.get("nile_valley_upper") or {}).get("latest_e_mv_km"), ".2f")
        eg_nd = format_number((eg_provs.get("nile_delta") or {}).get("latest_e_mv_km"), ".2f")
        eg_val = f"{eg_sh} mV/km"
        eg_meta = (
            f"500kV Valley: {eg_nv} | Delta: {eg_nd} mV/km | "
            f"|dB/dt|: {format_number(eg_ctx.get('db_dt_latest_nt_per_min'), '.2f')} nT/min | "
            f"Mag: {eg_ctx.get('station_code', '?')}"
        )
    else:
        eg_val = "Unavailable"
        eg_meta = str(eg_ctx.get("reason") or eg_ctx.get("error") or "Awaiting INTERMAGNET regional magnetometer.")

    diag_html = (
        f'<div class="card"><h3>Magnetopause Standoff (Shue 1998)</h3>'
        f'<div class="card-value">{_esc(format_number(mp.get("standoff_re"), ".2f"))} R_E</div>'
        f'<p class="muted">Subsolar GEO screen (&lt;=6.6 R_E): {"YES" if mp.get("geosynchronous_compression") else "NO"}</p></div>'
        f'<div class="card"><h3>Auroral Equatorward Screening</h3>'
        f'<div class="card-value">{_esc(format_number(aur.get("equatorward_geomag_lat_deg"), ".1f"))} deg</div>'
        f'<p class="muted">{_esc(aur.get("visibility_band", "UNAVAILABLE"))} (±{_esc(format_number(aur.get("uncertainty_deg"), ".1f"))}° geomag)</p></div>'
        f'<div class="card"><h3>L1→Earth Physics Nowcast (Shadow)</h3>'
        f'<p>Incoming: <strong>{_esc(str(phys_nc.get("incoming_condition") or "unknown").replace("_", " ").upper())}</strong> | '
        f'Quality: {_esc(prop_nc.get("data_freshness", "unavailable"))} / {_esc(prop_nc.get("propagation_quality", "unavailable"))}</p>'
        f'<p class="muted">L1 Obs: {_esc(l1_obs_str)} | Est. Arrival: {_esc(arr_str)}</p>'
        f'<p class="muted">Newell Family: {_esc(drv_avg_str)}</p>'
        f'<p class="muted">Watches — GEO: {_esc(geo_watch_st)} | Grid: {_esc(grid_watch_st)} | HF/Rad: {_esc(hf_watch_st)}</p></div>'
        f'<div class="card"><h3>Magnetosphere Coupling</h3>'
        f'<p>Boyle: <strong>{_esc(format_number(coup.get("polar_cap_potential_kv"), ".1f"))} kV</strong> | '
        f'Akasofu eps: <strong>{_esc(format_number(coup.get("akasofu_epsilon_gw"), ".1f"))} GW</strong></p>'
        f'<p class="muted">FAC Index: {_esc(format_number(coup.get("fac_activity_index"), ".2f"))}/10 | Newell: {_esc(format_number(coup.get("newell_coupling"), ".1f"))}</p>'
        f'<p class="muted">Bz&lt;-5 (6h): {_esc(format_number(coup.get("southward_bz_lt_5_hours_6h"), ".1f"))} h | Int eps (6h): {_esc(format_number(coup.get("integrated_epsilon_gj_6h"), ".0f"))} GJ</p></div>'
        f'<div class="card"><h3>L1 Shock &amp; Coplanarity</h3>'
        f'<p><strong>{_esc(shk.get("summary", "No shock"))}</strong></p>'
        f'<p class="muted">theta_Bn: {_esc(format_number(shk.get("coplanarity_angle_deg"), ".1f"))} deg | n2/n1: {_esc(format_number(shk.get("density_ratio"), ".2f"))} | B2/B1: {_esc(format_number(shk.get("bt_ratio"), ".2f"))}</p></div>'
        f'<div class="card"><h3>HUXt Solar Wind Model (Context-Only)</h3>'
        f'<p><strong>{_esc(huxt_line)}</strong></p>'
        f'<p class="muted">{_esc(huxt_meta)}</p>'
        f'<p class="muted">Barnard &amp; Owens (2022) HUXt (Front. Phys. 10:1005621, 30&rarr;240 R_sun, ConeCME) &middot; excluded from risk weights</p></div>'
        f'<div class="card"><h3>Solar-MACH Magnetic Connectivity (Context-Only)</h3>'
        f'<p><strong>{_esc(mach_line)}</strong></p>'
        f'<p class="muted">{_esc(mach_sub)}</p>'
        f'<p class="muted">{_esc(mach_bodies)}</p>'
        f'<p class="muted">Solar-MACH Parker-spiral screening (<a href="https://doi.org/10.3389/fspas.2022.1058810" target="_blank" rel="noopener noreferrer">Gieseler et al. 2023</a>) &middot; excluded from risk weights</p></div>'
        f'<div class="card"><h3>GEO &gt;=2 MeV Electrons (Charging Watch)</h3>'
        f'<div class="card-value">{_esc(geo_el_val)}</div>'
        f'<p class="muted">{_esc(geo_el_meta)}</p>'
        f'<p class="muted">NOAA SWPC ALTEF3 threshold (&ge;1,000 pfu) &middot; satellite internal-charging context only</p></div>'
        f'<div class="card"><h3>Egypt Geoelectric Field (1D MT Screening)</h3>'
        f'<div class="card-value">{_esc(eg_val)}</div>'
        f'<p class="muted">{_esc(eg_meta)}</p>'
        f'<p class="muted">1D layered Wait (1954) MT screening &middot; regional INTERMAGNET proxy &middot; Red Sea/Med coasts may amplify E ~2x-5x &middot; excluded from risk weights</p></div>'
        f'<details class="reading-guide diag-more-details">'
        f'<summary>Additional Science Context (SunPy Deep-Space, Storm Analogs &amp; System Matrix)</summary>'
        f'<div class="diagnostics-grid diag-subgrid">'
        f'<div class="card"><h3>STEREO-A &amp; 24h Risk Trend</h3>'
        f'<p>STEREO-A Sep: <strong>{_esc(format_number(stereo.get("separation_deg"), "+.1f"))} deg HEE</strong></p>'
        f'<p class="muted">24h Risk Trend: {_esc(trend.get("label", "INSUFFICIENT DATA"))}</p>'
        f'<p class="muted">Storm Analogs: {_esc(analog_str)}</p></div>'
        f'<div class="card"><h3>SunPy Deep-Space &amp; AR Context</h3>'
        f'<p>HEK: <strong>{int(hek_fl_count or 0)} FL</strong> / {int(hek_ar_count or 0)} AR / {int(hek_ch_count or 0)} CH</p>'
        f'<p class="muted">24h Flares: {_esc(flare_hist_line)} | Radio: {_esc(radio_burst_line)}</p>'
        f'<p class="muted">HMI SHARP: {_esc(sharp_line)}</p>'
        f'<p class="muted">HMI Reproj: {_esc(reproj_line)}</p>'
        f'<p class="muted">GOES-XRS T/EM: {_esc(goes_tem_line)}</p>'
        f'<p class="muted">LYRA LYTAF: {_esc(lytaf_line)}</p>'
        f'<p class="muted">SolO MAG (CDAWeb): {_esc(solo_line)}</p></div>'
        f'<div class="card"><h3>System Impact Matrix</h3><ul class="provenance">{impact_rows}</ul></div>'
        f'</div></details>'
    )
    reading_guide_html = (
        '<details class="reading-guide">'
        '<summary>Understanding Space Weather Readings (Quick Operator Reference)</summary>'
        '<div class="reading-guide-grid">'
        '<div><strong>Solar Flares (R-Scale / X-Ray):</strong> B (&lt;1e-6), C (1e-6), M1+ (1e-5, R1 HF blackout), X1+ (1e-4, R3+ wide HF blackout).</div>'
        '<div><strong>Protons vs. GEO Electrons:</strong> &ge;10 MeV protons drive polar-cap HF absorption (S1 &ge;10 pfu), whereas &ge;2 MeV electrons (&ge;1,000 pfu) drive GEO satellite internal dielectric charging.</div>'
        '<div><strong>Solar Wind &amp; IMF Bz:</strong> Negative (southward) Bz opens Earth&rsquo;s magnetopause to reconnection; sustained Bz &le; -10 nT + V &ge; 500 km/s drives G2–G4 storms.</div>'
        '<div><strong>Magnetopause (Shue r0) &amp; Dst:</strong> r0 &le; 6.6 R_E puts dayside GEO orbit near/outside the magnetosheath; Dst &le; -50 nT marks a moderate geomagnetic storm.</div>'
        '</div></details>'
    )
    diag_html = diag_html + reading_guide_html

    l1_val = snap.get("l1_validation") or {}
    l1_sources = l1_val.get("sources") or {}
    rec_src = l1_val.get("recommended_source")

    def _l1_role_label(src_name: str, sm: Dict[str, Any]) -> str:
        if sm.get("active"):
            has_pl = sm.get("has_plasma")
            has_mg = sm.get("has_mag")
            if has_pl is False and has_mg is True:
                return "ACTIVE (NO PLASMA)"
            if has_mg is False and has_pl is True:
                return "ACTIVE (NO MAG)"
            return "ACTIVE"
        if rec_src and src_name == rec_src:
            return "FAILOVER (SELECTED)"
        return "ELIGIBLE" if sm.get("eligible") else "STALE"

    if l1_sources:
        l1_rows = "".join(
            f"<tr><td><strong>{_esc(src)}</strong></td>"
            f"<td>{_esc(_l1_role_label(src, sm))}</td>"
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
    swpc_active = [
        a for a in (swpc_alerts_info.get("active") or [])
        if isinstance(a, dict) and _is_active_swpc_bulletin(a, ref_dt)
    ]
    swpc_alerts_html = ""
    if swpc_active:
        al_rows = "".join(
            f"<tr><td>{_esc(a.get('severity'))}</td><td>{_esc(a.get('alert_type'))}</td><td>{_esc(a.get('issue_datetime'))}</td><td>{_format_expandable_text(a.get('message') or '', preview_chars=240)}</td></tr>"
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

    preferred_qv = ("sdo_aia_193", "sdo_aia_304", "sdo_hmi_magnetogram", "lasco_c2", "solo_eui_fsi174", "ovation_north")
    by_key_img = {p.key: p for p in imagery_plates}
    qv_plates: List[PlateRecord] = [by_key_img[k] for k in preferred_qv if k in by_key_img]
    for p in imagery_plates:
        if len(qv_plates) >= 6:
            break
        if p not in qv_plates:
            qv_plates.append(p)
    if qv_plates:
        qv_tiles = "".join(
            f'<button type="button" class="quickview-tile open-image" '
            f'data-src="{_esc(asset_prefix + p.relative_path)}" '
            f'data-title="{_esc(p.title)}" '
            f'data-meta="Obs: {_esc(p.observation_time_utc or "N/A")} | Source: {_esc(p.source or "Observatory")}">'
            f'<img src="{_esc(asset_prefix + p.relative_path)}" alt="{_esc(p.title)}" loading="lazy">'
            f'<span class="qv-cap"><strong>{_esc(p.title)}</strong>'
            f'<small>{_esc(str(p.observation_time_utc or "N/A")[:16].replace("T", " "))} UTC</small></span>'
            f'</button>'
            for p in qv_plates
        )
        solar_quickview_strip = (
            f'<section id="solar-quickview" class="panel solar-quickview" data-view-group="overview" aria-labelledby="qv-heading">\n'
            f'  <div class="section-head qv-head">'
            f'    <div><h2 id="qv-heading">Live Solar Disc &amp; Corona Quick-View</h2>'
            f'    <p>Click any plate to enlarge &middot; full {len(imagery_plates)}-plate observatory gallery in Solar Imagery</p></div>'
            f'    <button type="button" class="btn-pill" data-switch-tab="imagery">View all {len(imagery_plates)} observatory plates &rarr;</button>'
            f'  </div>\n'
            f'  <div class="quickview-grid">{qv_tiles}</div>\n'
            f'</section>'
        )
    else:
        solar_quickview_strip = ""

    forecast_plates = [p for p in figure_plates if p.section == "forecast" or p.key in ("risk_timeline", "risk_trend", "geomagnetic", "auroral_boundary")]
    sw_plates = [p for p in figure_plates if p.section == "solar-wind" or p.key == "solar_wind"]
    ev_plates = [p for p in figure_plates if p not in forecast_plates and p not in sw_plates]

    forecast_plates_html = "\n".join(_render_plate_card(p, i, has_interactive=True) for i, p in enumerate(forecast_plates, 1)) or '<p class="muted">No forecast figures generated.</p>'
    sw_plates_html = "\n".join(_render_plate_card(p, i, has_interactive=True) for i, p in enumerate(sw_plates, 1)) or '<p class="muted">No solar wind stack generated.</p>'
    ev_plates_html = "\n".join(_render_plate_card(p, i, has_interactive=True) for i, p in enumerate(ev_plates, 1)) or '<p class="muted">No event figures generated.</p>'

    interactive_html = (
        f'<iframe src="{_esc(asset_prefix)}interactive_timeline.html" class="interactive-frame" title="Interactive Operational Risk Timeline" loading="lazy"></iframe>'
        if static_mode
        else ""
    )

    events_html = _render_events_section(snap, diag)
    all_unavail = list(unavailable_plates or diag.get("unavailable_plates") or [])
    imagery_html = _render_imagery_section(snap, imagery_plates, all_unavail, asset_prefix=asset_prefix)

    spark = extra.get("l1_sparkline") or {"labels": [], "speed": [], "bz": []}
    static_telemetry_json = json.dumps(spark, ensure_ascii=False).replace("<", "\\u003c")
    chart_data_payload = _extract_embedded_chart_data(snap, diag, evs)
    chart_data_json = json.dumps(chart_data_payload, ensure_ascii=False).replace("<", "\\u003c")
    cme_ecliptic_json = json.dumps(_build_cme_ecliptic_payload(snap, diag, evs), ensure_ascii=False).replace("<", "\\u003c")
    ar_disc_json = json.dumps(diag.get("active_region_disc") or [], ensure_ascii=False).replace("<", "\\u003c")

    op_read = diag.get("operational_read") or {}
    quiet_ctx = diag.get("quiet_context") or {}
    moon = quiet_ctx.get("moon_phase") or {}
    last_mx = quiet_ctx.get("last_m_or_x_flare")
    last_gst = quiet_ctx.get("last_g1_plus_storm")
    op_bullets = "".join(f"<li>{_esc(b)}</li>" for b in (op_read.get("bullets") or ()))
    moon_txt = f"{moon.get('phase_name', 'N/A')} ({moon.get('illumination_pct', '?')}%)" if moon else "N/A"
    mx_txt = f"{last_mx.get('class_type')} ({str(last_mx.get('peak_time') or '')[:10]})" if isinstance(last_mx, dict) else "None in window"
    gst_txt = f"Kp {format_number(last_gst.get('max_kp'), '.1f')} ({str(last_gst.get('start_time') or '')[:10]})" if isinstance(last_gst, dict) else "None in window"
    el_pill_txt = (
        f"{format_number(geo_el.get('flux_2mev_pfu'), '.0f')} pfu ({geo_el.get('charging_level', 'NOMINAL')})"
        if geo_el.get("available")
        else "N/A"
    )
    op_headline = op_read.get("headline") or f"{exec_sec['level']} ({exec_sec['score_display']})"
    op_bullets_html = f'<ul class="op-read-list">{op_bullets}</ul>' if op_bullets else '<p class="muted">Situation briefing will populate from live telemetry.</p>'
    operational_read_panel = (
        f'<section id="operational-read-panel" class="panel op-read-panel" data-view-group="overview" aria-labelledby="op-read-heading">'
        f'<div class="op-read-head"><h2 id="op-read-heading">Operational Read</h2>'
        f'<span class="mono-pill">{_esc(op_headline)}</span></div>'
        f'{op_bullets_html}'
        f'<div class="context-pills">'
        f'<span class="ctx-pill"><strong>Moon:</strong> {_esc(moon_txt)}</span>'
        f'<span class="ctx-pill"><strong>HF D-Layer:</strong> {_esc(quiet_ctx.get("hf_d_layer_status") or "NORMAL")}</span>'
        f'<span class="ctx-pill"><strong>GEO &ge;2 MeV e-:</strong> {_esc(el_pill_txt)}</span>'
        f'<span class="ctx-pill"><strong>Last M/X Flare:</strong> {_esc(mx_txt)}</span>'
        f'<span class="ctx-pill"><strong>Last G1+ Storm:</strong> {_esc(gst_txt)}</span>'
        f'</div></section>'
    )

    live_chart_block = (
        '<div class="live-chart-card">'
        '<div class="plate-header"><strong>24-Hour L1 Solar Wind &amp; IMF Bz Stream (Hover curve for real values)</strong>'
        '<span id="chart-stream-badge" class="badge status-valid">SNAPSHOT</span></div>'
        '<div class="live-chart-wrap"><canvas id="live-telemetry-chart"></canvas></div>'
        '</div>'
    )

    cme_ecliptic_block = (
        '<div id="cme-ecliptic-card" class="ecliptic-card">'
        '<div class="plate-header">'
        '<div><strong>Top-View Heliocentric Ecliptic CME &amp; HUXt Solar Wind Propagation</strong>'
        '<span class="muted ecliptic-sub">Analytical Vrsnak Drag-Based Model (21.5 R_sun &rarr; 1 AU) + Barnard &amp; Owens (2022) HUXt wind field + Solar-MACH Parker-spiral connectivity</span></div>'
        '<div class="ecliptic-head-right">'
        '<div class="ecliptic-mode-tabs" role="group" aria-label="CME visualization mode">'
        '<button type="button" class="deck-tab-btn active" data-ecliptic-mode="ecliptic">Ecliptic + N-S</button>'
        '<button type="button" class="deck-tab-btn" data-ecliptic-mode="magnetosphere">Magnetosphere (Shue)</button>'
        '<button type="button" class="deck-tab-btn" data-ecliptic-mode="time_distance">Time-Distance</button>'
        '</div>'
        '<span id="ecliptic-time-readout" class="mono-pill">NOW</span>'
        '</div>'
        '</div>'
        '<div class="ecliptic-canvas-wrap"><canvas id="cme-ecliptic-canvas" width="900" height="440" aria-label="Top-view Sun-to-Earth CME propagation animation"></canvas></div>'
        '<div class="ecliptic-controls">'
        '<button id="ecliptic-play-btn" type="button" class="btn-pill">Pause</button>'
        '<button id="ecliptic-now-btn" type="button" class="btn-pill">NOW</button>'
        '<button id="ecliptic-eta-btn" type="button" class="btn-pill">Jump to ETA</button>'
        '<label class="ecliptic-slider-wrap" for="ecliptic-slider"><span>Offset (h)</span>'
        '<input id="ecliptic-slider" type="range" min="-48" max="96" step="0.5" value="0"></label>'
        '<button id="ecliptic-speed-btn" type="button" class="btn-pill">3x</button>'
        '<button id="ecliptic-ensemble-btn" type="button" class="btn-pill">Ensemble: ON</button>'
        '<button id="ecliptic-cone-btn" type="button" class="btn-pill">Front: GCS Cone</button>'
        '<button id="ecliptic-spirals-btn" type="button" class="btn-pill">Spirals: ON</button>'
        '<button id="ecliptic-solo-btn" type="button" class="btn-pill">CMEs: All</button>'
        '<span id="ecliptic-status-line" class="muted ecliptic-status">Initializing ecliptic propagation...</span>'
        '</div>'
        '</div>'
    )

    dq_feeds = list(((snap.get("data_quality") or {}).get("feeds") or {}).values())
    usable_n = sum(1 for f in dq_feeds if f.get("quality_status") in ("VALID", "QUIET"))
    total_n = len(dq_feeds) or 1
    feed_avail_pct = round((usable_n / total_n) * 100.0) if dq_feeds else (100 if qual["required_ready"] else 0)

    if dq_feeds:
        def _feed_badge_cls(st: Any) -> str:
            s = str(st or "").upper()
            if s == "VALID":
                return "status-valid"
            if s == "STALE":
                return "status-stale"
            if s == "QUIET":
                return "status-quiet"
            return "status-unavailable"

        def _feed_notes(fd: Dict[str, Any]) -> str:
            if fd.get("error"):
                return str(fd["error"])
            if str(fd.get("quality_status") or "").upper() == "QUIET":
                return "0 events in lookback window"
            return "None"

        def _fmt_health_utc(raw_ts: Any) -> str:
            dt = parse_utc_timestamp(raw_ts)
            if dt is not None:
                return ensure_utc(dt).strftime("%Y-%m-%d %H:%M:%S UTC")
            return str(raw_ts or "N/A")

        valid_n = sum(1 for f in dq_feeds if str(f.get("quality_status") or "").upper() == "VALID")
        quiet_n = sum(1 for f in dq_feeds if str(f.get("quality_status") or "").upper() == "QUIET")
        unavail_n = max(0, len(dq_feeds) - valid_n - quiet_n)
        req_lbl = "Required: READY" if qual["required_ready"] else "Required: DEGRADED"
        summary_bar_html = (
            '<div class="health-summary-bar">'
            f'<span class="ctx-pill"><strong>{_esc(req_lbl)}</strong></span>'
            f'<span class="ctx-pill">Availability: <strong>{usable_n}/{total_n} ({feed_avail_pct}%)</strong></span>'
            f'<span class="ctx-pill">Valid: <strong>{valid_n}</strong> &middot; Quiet (0 events): <strong>{quiet_n}</strong> &middot; Unavailable: <strong>{unavail_n}</strong></span>'
            f'<span class="ctx-pill">Optional DONKI: <strong>{_esc(qual["donki_status"])}</strong></span>'
            '</div>'
        )

        h_rows = "".join(
            f"<tr><td><strong>{_esc(f.get('product'))}</strong></td><td>{_esc(f.get('provider'))}</td>"
            f"<td><span class=\"badge {_feed_badge_cls(f.get('quality_status'))}\">{_esc(f.get('quality_status'))}</span></td>"
            f"<td>{_esc(f.get('valid_count', 0))} / {_esc(f.get('invalid_count', 0))}</td>"
            f"<td>{_esc(_fmt_health_utc(f.get('retrieved_at')))}</td><td>{_esc(_feed_notes(f))}</td></tr>"
            for f in dq_feeds
        )
        health_table_section = (
            f'{summary_bar_html}'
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

    probs = extra.get("flare_probabilities") or {}
    upcoming_cme_n = sum(
        1 for c in diag["cme_arrivals"]
        if is_finite_number(c.get("hours_until_arrival")) and float(c["hours_until_arrival"]) >= -6.0
    )
    executive_cards = (
        f'<article class="card"><h3>Current state</h3><div class="big">{_esc(risk_level)}</div>'
        f'<p class="muted">Composite: {_esc(exec_sec["score_display"])} | Dominant: {_esc(exec_sec["dominant_factor"])}</p></article>'
        f'<article class="card"><h3>Next 48 hours</h3><div class="big">Kp {_esc(fc["peak_kp_display"])}</div>'
        f'<p class="muted">M: {_esc(format_percent(probs.get("m_class_1_day")))} | X: {_esc(format_percent(probs.get("x_class_1_day")))} | Earth CMEs: {upcoming_cme_n} upcoming</p></article>'
        f'<article class="card"><h3>Main concern</h3><div class="big">{_esc(exec_sec["dominant_factor"])}</div>'
        f'<p class="muted">{_esc((exec_sec["concerns"] or ["None"])[0])}</p></article>'
        f'<article class="card"><h3>Data status</h3><div class="big">{usable_n}/{total_n}</div>'
        f'<p class="muted">Feed availability {feed_avail_pct}% | DONKI: {_esc(qual["donki_status"])}</p></article>'
    )
    threats_html = (
        '<ul class="threat-list">' + "".join(f"<li>{_esc(t)}</li>" for t in diag["threats"][:8]) + "</ul>"
        if diag["threats"]
        else ""
    )

    kpi_ribbon_html, forecast_quick_strip_html = _render_kpi_ribbon(snap, diag, evs, fc, incidents, ref_dt=ref_dt)
    live_monitor_body = _render_live_risk_monitor_body(snap, diag, risk_class, static_mode=static_mode)
    alerts_feed_html = _render_alerts_event_feed(diag, evs, incidents, ref_dt=ref_dt)

    if report_download_endpoint is None and static_mode:
        import os
        report_download_endpoint = os.environ.get("REPORT_DOWNLOAD_FORM_ENDPOINT") or ""

    if rebuild_workflow_url is None and static_mode:
        import os
        rebuild_workflow_url = os.environ.get(
            "SMC_REBUILD_WORKFLOW_URL",
            "https://github.com/Zixc1/solar-mission-control/actions/workflows/publish-online-space-weather.yml",
        ).strip()

    header_rebuild_link = ""
    if static_mode and rebuild_workflow_url and rebuild_workflow_url.startswith("https://"):
        header_rebuild_link = (
            f'<a id="rebuild-workflow-link" class="btn-pill btn-pill-link" '
            f'href="{_esc(rebuild_workflow_url)}" target="_blank" rel="noopener noreferrer" '
            f'title="Open GitHub Actions to run Publish Online Space Weather Website">Rebuild Site</a>'
        )

    download_section = ""
    header_download_btn = ""
    if report_download_endpoint:
        ep_esc = _esc(report_download_endpoint)
        file_esc = _esc(report_download_file)
        header_download_btn = '<button id="download-report-open" type="button" class="btn-primary">Download PDF</button>'
        dl_help = _help_btn("report_download", "Comprehensive PDF Report")
        download_section = (
            f'<section id="report-download" class="panel" data-view-group="diagnostics" aria-labelledby="dl-heading">\n'
            f'  <div class="section-head"><div class="head-title-row"><h2 id="dl-heading">Download Comprehensive PDF Report</h2>{dl_help}</div>'
            f'  <p>Export PDF dossier, ReportSnapshot JSON, interactive timeline &amp; text report</p></div>\n'
            f'  <form id="download-form" class="download-form" action="{ep_esc}" method="POST" data-download-endpoint="{ep_esc}" data-report-file="{file_esc}">\n'
            f'    <div class="form-row">\n'
            f'      <label for="download-email">Operator / Researcher Email: </label>\n'
            f'      <input id="download-email" type="email" name="email" autocomplete="email" required maxlength="254" placeholder="name@example.org">\n'
            f'    </div>\n'
            f'    <label class="consent-row" for="download-consent">\n'
            f'      <input id="download-consent" type="checkbox" name="consent" value="yes" required>\n'
            f'      <span>I consent to my email being submitted via Formspree to the site author (Ahmed.A.E) to record this PDF report download.</span>\n'
            f'    </label>\n'
            f'    <p class="privacy-note">Privacy notice: Submitting this form transmits your email through <strong>Formspree</strong> (<a href="https://formspree.io/legal/privacy-policy" target="_blank" rel="noopener noreferrer">formspree.io privacy policy</a>) to the author (<code>ahmed.abdo@science.tanta.edu.eg</code>) solely to log PDF report downloads. Emails are never sold or shared for advertising; the JSON, interactive timeline, and text report links below require no email.</p>\n'
            f'    <input type="hidden" name="subject" value="Solar Mission Control full report download">\n'
            f'    <input type="hidden" name="recipient_reference" value="ahmed.abdo@science.tanta.edu.eg">\n'
            f'    <input type="hidden" name="report_file" value="{file_esc}">\n'
            f'    <input type="hidden" name="publication_id" value="{_esc(publication_id or "")}">\n'
            f'    <input type="text" name="company" tabindex="-1" autocomplete="off" class="sr-honeypot" aria-hidden="true">\n'
            f'    <div class="form-actions">\n'
            f'      <button id="download-submit" type="submit" class="btn-primary">Record Email &amp; Download PDF</button>\n'
            f'    </div>\n'
            f'    <div id="download-status" class="download-status" role="status" aria-live="polite"></div>\n'
            f'  </form>\n'
            f'  <div class="action-links">\n'
            f'    <a class="action-link" href="report_snapshot.json">Snapshot JSON</a>\n'
            f'    <a class="action-link" href="interactive_timeline.html">Interactive Risk Timeline</a>\n'
            f'    <a class="action-link" href="report.txt">Full Text Report</a>\n'
            f'  </div>\n'
            f'</section>'
        )

    stream_badge_text = "Static Snapshot (15m auto)" if static_mode else "Stream: Connecting"
    stream_badge_class = "status-valid" if static_mode else "status-disconnected"
    last_event_hidden = " hidden" if static_mode else ""

    return dash_tpl.format(
        asset_prefix=_esc(asset_prefix),
        static_mode=_esc("true" if static_mode else "false"),
        generated_at=_esc(snap.get("generated_at")),
        generated_at_display=_esc(_fmt_short_utc(snap.get("generated_at"))),
        forecast_issued_at=_esc(fc["nowcast_issued_at"]),
        forecast_issued_display=_esc(_fmt_short_utc(fc["nowcast_issued_at"])),
        stream_badge_text=_esc(stream_badge_text),
        stream_badge_class=_esc(stream_badge_class),
        last_event_hidden=last_event_hidden,
        quality_banner=banner_html,
        header_download_btn=header_download_btn,
        header_rebuild_link=header_rebuild_link,
        kpi_ribbon_html=kpi_ribbon_html,
        forecast_quick_strip_html=forecast_quick_strip_html,
        operational_read_panel=operational_read_panel,
        solar_quickview_strip=solar_quickview_strip,
        risk_class=_esc(risk_class),
        risk_level=_esc(risk_level),
        risk_score_display=_esc(exec_sec["score_display"]),
        risk_gauge_score=risk_gauge_score,
        risk_gauge_text=_esc(risk_gauge_text),
        live_monitor_body=live_monitor_body,
        executive_cards=executive_cards,
        risk_concerns=_esc(concerns_str),
        threats_html=threats_html,
        alerts_feed_html=alerts_feed_html,
        provenance_panel=provenance_html,
        condition_cards=condition_cards_html,
        forecast_section="\n".join(fc_items),
        live_chart_block=live_chart_block,
        cme_ecliptic_block=cme_ecliptic_block,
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
        chart_data_json=chart_data_json,
        cme_ecliptic_json=cme_ecliptic_json,
        ar_disc_json=ar_disc_json,
        run_id=_esc(snap.get("run_id")),
        publication_id=_esc(publication_id or ""),
        help_kpi_ribbon=_help_btn("kpi_ribbon", "Live Space Weather Telemetry Ribbon"),
        help_risk_monitor=_help_btn("risk_monitor", "Live Operational Risk Monitor"),
        help_alerts_feed=_help_btn("alerts_feed", "Alerts & Event Feed"),
        help_observed=_help_btn("observed_conditions", "Observed Conditions"),
        help_forecast=_help_btn("forecast_outlook", "Forecast Outlook & Nowcast"),
        help_diagnostics=_help_btn("diagnostics", "Experimental Diagnostics"),
        help_solar_wind=_help_btn("solar_wind", "L1 Solar Wind Fleet & Stack"),
        help_events=_help_btn("events", "Recent Solar Events & CMEs"),
        help_incidents=_help_btn("incidents", "Active Alert Incidents & SWPC Advisories"),
        help_imagery=_help_btn("imagery", "Solar Disc, Corona & SunPy Observatory Imagery"),
        help_health=_help_btn("data_health", "Data Freshness & Availability"),
        help_full_report=_help_btn("full_report", "Full Operational Text Report"),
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
