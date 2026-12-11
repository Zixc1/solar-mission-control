"""Plain-text operational 14-section report rendered strictly from one ReportSnapshot."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

from solar_mission_control.domain.snapshots import ReportSnapshot, unfreeze_value
from solar_mission_control.processing.finite_numbers import is_finite_number
from solar_mission_control.reporting.formatting import format_number, format_percent, format_scientific
from solar_mission_control.reporting.plate_registry import PlateRecord
from solar_mission_control.reporting.sections import (
    build_conditions_section,
    build_diagnostics_section,
    build_events_section,
    build_executive_section,
    build_forecast_section,
    build_quality_section,
)


def _ascii_bar(value: Optional[float], max_val: float = 100.0, width: int = 20) -> str:
    if not is_finite_number(value):
        return f"[{'-' * width}] N/A (unavailable)"
    val = float(value)  # type: ignore[arg-type]
    filled = max(0, min(width, int((val / max(1e-9, max_val)) * width)))
    return f"[{'#' * filled}{'.' * (width - filled)}] {val:5.1f}%"


def _count_bar(count: int, max_count: int = 20) -> str:
    filled = max(0, min(max_count, int(count)))
    return f"[{'#' * filled}{'.' * (max_count - filled)}] {count:3d}"


def _prob_bar(value: Optional[float]) -> str:
    if not is_finite_number(value):
        return "(unavailable)"
    filled = int(max(0.0, min(100.0, float(value))) / 5.0)  # type: ignore[arg-type]
    return "#" * filled


def compute_system_impacts(risk: Dict[str, Any]) -> List[tuple[str, str]]:
    """Compute operational 9-system impact matrix honoring N/A/UNKNOWN when components missing."""
    comp = risk.get("component_assessments") or {}
    xr_s = (comp.get("xray") or {}).get("score")
    pr_s = (comp.get("protons") or {}).get("score")
    gm_s = (comp.get("kp") or {}).get("score")

    impacts = {
        "HF Radio Communications": "MINIMAL",
        "Satellite Operations": "MINIMAL",
        "GPS/Navigation": "MINIMAL",
        "Power Grid Systems": "MINIMAL",
        "Aviation (Polar Routes)": "MINIMAL",
        "Spacecraft Electronics": "MINIMAL",
        "Astronaut Radiation": "MINIMAL",
        "Pipeline Operations": "MINIMAL",
        "Aurora Visibility": "NORMAL",
    }
    if not is_finite_number(xr_s):
        impacts["HF Radio Communications"] = "UNKNOWN"
    elif float(xr_s) >= 60.0:  # type: ignore[arg-type]
        impacts["HF Radio Communications"] = "SEVERE"
        impacts["Satellite Operations"] = "MODERATE"
    elif float(xr_s) >= 40.0:  # type: ignore[arg-type]
        impacts["HF Radio Communications"] = "MODERATE"
        impacts["Satellite Operations"] = "MODERATE"

    if not is_finite_number(pr_s):
        impacts["Aviation (Polar Routes)"] = "UNKNOWN"
        impacts["Astronaut Radiation"] = "UNKNOWN"
    elif float(pr_s) >= 60.0:  # type: ignore[arg-type]
        impacts["Aviation (Polar Routes)"] = "SEVERE"
        impacts["Astronaut Radiation"] = "SEVERE"
        impacts["Spacecraft Electronics"] = "MODERATE"
    elif float(pr_s) >= 40.0:  # type: ignore[arg-type]
        impacts["Aviation (Polar Routes)"] = "MODERATE"
        impacts["Astronaut Radiation"] = "MODERATE"

    if not is_finite_number(gm_s):
        impacts["GPS/Navigation"] = "UNKNOWN"
        impacts["Power Grid Systems"] = "UNKNOWN"
    elif float(gm_s) >= 60.0:  # type: ignore[arg-type]
        impacts["GPS/Navigation"] = "SEVERE"
        impacts["Power Grid Systems"] = "MODERATE"
        impacts["Pipeline Operations"] = "MODERATE"
        impacts["Aurora Visibility"] = "ENHANCED"
    elif float(gm_s) >= 40.0:  # type: ignore[arg-type]
        impacts["GPS/Navigation"] = "MODERATE"
        impacts["Aurora Visibility"] = "ENHANCED"

    return list(impacts.items())


def render_text_report(
    snapshot: ReportSnapshot | Dict[str, Any],
    *,
    plates: Sequence[PlateRecord] = (),
) -> str:
    """Render comprehensive 14-section deterministic text report from one ReportSnapshot."""
    snap = snapshot.to_dict() if isinstance(snapshot, ReportSnapshot) else unfreeze_value(snapshot)
    exec_sec = build_executive_section(snap)
    conds = build_conditions_section(snap)
    fc = build_forecast_section(snap)
    qual = build_quality_section(snap)
    evs = build_events_section(snap)
    diag = build_diagnostics_section(snap)

    risk = snap.get("risk") or {}
    comp = risk.get("component_assessments") or {}
    l1_val = snap.get("l1_validation") or {}
    nowcast = snap.get("nowcast") or {}
    dq = snap.get("data_quality") or {}
    extra = diag["conditions_extra"]
    cme_arrivals = diag["cme_arrivals"]
    coupling = diag["coupling"]
    shock = diag["shock"]
    mp = diag["magnetopause"]
    aur = diag["auroral"]
    stereo = diag["stereo_geometry"]
    analogs = diag["storm_analogs"]
    threats = diag["threats"]

    feeds = list((dq.get("feeds") or {}).values())
    usable_feeds = sum(1 for f in feeds if f.get("quality_status") in ("VALID", "QUIET"))
    feed_avail_pct = round((usable_feeds / len(feeds)) * 100.0) if feeds else (100 if qual["required_ready"] else 0)

    raw_score = risk.get("score")
    obs_only = risk.get("observations_only_score")
    fc_comp = risk.get("forecast_component_score")
    mon_cadence = (
        "Enhanced / Degraded Data (Manual Verification Required)"
        if raw_score is None
        else ("Continuous (5-min intervals)" if float(raw_score) >= 60 else ("Enhanced (15-min intervals)" if float(raw_score) >= 40 else "Standard (hourly)"))
    )

    lines: List[str] = [
        "=" * 80,
        "         SOLAR MISSION CONTROL 6.2 - COMPREHENSIVE SPACE WEATHER REPORT",
        "=" * 80,
        f"  Report Generated: {snap.get('generated_at')}",
        "  Prepared by:      Ahmed.A.E",
        "  Contact:          ahmed.abdo@science.tanta.edu.eg",
        f"  Run ID:           {snap.get('run_id')}",
        f"  Content Hash:     {str(snap.get('content_hash', ''))[:16]}",
        f"  Config Hash:      {qual['config_hash']}",
        "",
        "-" * 80,
        "                              1. EXECUTIVE SUMMARY",
        "-" * 80,
        f"  BLENDED RISK:      {exec_sec['level']} ({exec_sec['score_display']}) [{exec_sec['assessment_status']}]",
        f"  FORECAST OUTLOOK:  {fc['outlook_level']} ({fc['outlook_summary']})",
        f"  Feed Availability: {feed_avail_pct}% ({usable_feeds}/{len(feeds) or 1} usable feeds)",
        "",
        "  BLENDED SCORE COMPOSITION:",
        f"    Observation component: {format_number(obs_only, '.1f')}/100 (GOES, RTSW, SWPC)",
        f"    Forecast component:    {format_number(fc_comp, '.1f')}/100 (Kp forecast, flare probability)",
        f"    Blended risk:          {exec_sec['score_display']}",
        "",
        "  OBSERVATION BREAKDOWN:",
        f"    Solar X-Ray Risk:     {_ascii_bar((comp.get('xray') or {}).get('score'))}",
        f"    Proton Radiation:     {_ascii_bar((comp.get('protons') or {}).get('score'))}",
        f"    Geomagnetic Activity: {_ascii_bar((comp.get('kp') or {}).get('score'))}",
        f"    Solar Wind Impact:    {_ascii_bar((comp.get('solar_wind') or {}).get('score'))}",
        "",
        f"    Dominant Risk Factor:   {exec_sec['dominant_factor']}",
        f"    Recommended Monitoring: {mon_cadence}",
        "",
        "  PRIMARY CONCERNS:",
    ]
    for c in exec_sec["concerns"] or ["None"]:
        lines.append(f"    - {c}")
    lines.append("")
    lines.append("  IDENTIFIED THREATS:")
    for t in (threats[:15] if threats else ["No immediate space-weather threats identified."]):
        lines.append(f"    - {t}")

    cond_map = {c["key"]: c for c in conds}
    sw_c = (snap.get("conditions") or {}).get("solar_wind") or {}
    gm_c = (snap.get("conditions") or {}).get("geomagnetic") or {}
    xr_c = (snap.get("conditions") or {}).get("xray") or {}
    pr_c = (snap.get("conditions") or {}).get("protons") or {}
    lines.extend([
        "",
        "-" * 80,
        "                       2. CURRENT CONDITIONS (WITH PROVENANCE)",
        "-" * 80,
        "    SOLAR X-RAY ACTIVITY",
        f"      Current Flux:      {format_scientific(xr_c.get('flux_long'))} W/m2 | Class: {extra.get('xray_class', 'N/A')}",
        f"      R-Scale Level:     {extra.get('r_scale_label', 'R0 (None)')}",
        f"      24h Peak / Avg:    {extra.get('xray_peak_24h_class', 'N/A')} ({format_scientific(extra.get('xray_peak_24h'))}) / {format_scientific(extra.get('xray_avg_24h'))} | Trend: {extra.get('xray_trend', 'UNAVAILABLE')}",
        "",
        "    ENERGETIC PROTON ENVIRONMENT",
        f"      >10 / >50 / >100 MeV: {format_number(pr_c.get('flux_10mev'), '.2f')} / {format_number(extra.get('proton_50mev'), '.2f')} / {format_number(extra.get('proton_100mev'), '.3f')} pfu",
        f"      S-Scale / Storm:   {extra.get('s_scale_label', 'S0 (None)')} | Active: {'Yes' if extra.get('proton_storm_active') else 'None'} | 72h Peak: {format_number(extra.get('proton_72h_peak'), '.2f')} pfu",
        "",
        "    INTERPLANETARY MEDIUM (L1)",
        f"      Selected Source:   {sw_c.get('source') or qual['l1_source']} ({qual['l1_reason']})",
        f"      Speed / Density:   {format_number(sw_c.get('speed'), '.0f')} km/s / {format_number(sw_c.get('density'), '.1f')} cm^-3 | T_p: {format_scientific(extra.get('solar_wind_temperature'))} K",
        f"      IMF Bz / |B|:      {format_number(sw_c.get('bz'), '+.2f')} nT / {format_number(sw_c.get('bt'), '.1f')} nT | Pdyn: {format_number(extra.get('dynamic_pressure_npa'), '.2f')} nPa",
        f"      Newell Coupling:   {format_number(extra.get('newell_coupling'), '.1f')} | Geoeffectiveness: {extra.get('geoeffectiveness', 'Unknown')}",
        "",
        "    GEOMAGNETIC ACTIVITY",
        f"      Current Kp / Dst:  {format_number(gm_c.get('kp'), '.1f')} ({extra.get('g_scale_label', 'G0 (None)')}) / {format_number(gm_c.get('dst'), '.0f')} nT (Context-Only)",
        f"      24h Kp Max / Min:  {format_number(extra.get('kp_24h_max'), '.1f')} / {format_number(extra.get('kp_24h_min'), '.1f')} | Est Ap: {extra.get('ap_estimate', 'N/A')}",
        f"      Aurora Screening:  ~{format_number(aur.get('equatorward_geomag_lat_deg'), '.1f')} deg geomag lat ({aur.get('visibility_band', 'UNAVAILABLE')})",
        "",
        "    PER-CHANNEL PROVENANCE LEDGER",
    ])
    for card in conds:
        lines.append(
            f"      {card['title']:32s}: {card['display_value']} {card['units']} "
            f"[{card['status_label']}] | src={card['source']} | obs={card['observation_time']} | ret={card['retrieved_at']} | flags={card['quality_flags']}"
        )

    lines.extend([
        "",
        "-" * 80,
        "           3. L1 FLEET, NOWCAST & EXPERIMENTAL DIAGNOSTICS",
        "-" * 80,
        f"    L1 Fleet Status: {l1_val.get('fleet_status', 'UNAVAILABLE')} | Active: {l1_val.get('active_source', 'N/A')} | Recommended: {l1_val.get('recommended_source', 'N/A')} | Despiked: {qual['despike_edits_count']}",
    ])
    for src, sm in sorted((l1_val.get("sources") or {}).items()):
        flag = "ACTIVE" if sm.get("active") else ("ELIGIBLE" if sm.get("eligible") else "STALE")
        lines.append(
            f"      {src:<12s} [{flag:<8s}] | v={format_number(sm.get('median_speed'), '.0f')} km/s | Bz={format_number(sm.get('median_bz'), '+.1f')} nT | |B|={format_number(sm.get('median_bt'), '.1f')} nT | n={sm.get('sample_count', 0)}"
        )
    lines.append("")
    lines.append(f"    GEOMAGNETIC 1-6H NOWCAST (Issued: {fc['nowcast_issued_at']} | L1: {fc['nowcast_selected_l1']}):")
    if fc["nowcast_available"]:
        for horizon, pred in sorted((fc["nowcast_predictions"] or {}).items()):
            lines.append(
                f"      +{horizon}: Dst {format_number(pred.get('dst_nt'), '.1f')} nT "
                f"(Spread: [{format_number(pred.get('ensemble_mean_minus_std_nt'), '.1f')}, {format_number(pred.get('ensemble_mean_plus_std_nt'), '.1f')}]) "
                f"| Kp ~{format_number(pred.get('kp_estimate'), '.2f')} [{pred.get('target_semantics')}]"
            )
    else:
        lines.append("      Insufficient aligned archive for operational Dst nowcast.")

    lines.extend([
        "",
        "    EXPERIMENTAL DIAGNOSTICS (NON-OPERATIONAL):",
        f"      Magnetopause Standoff (Shue 1998): {format_number(mp.get('standoff_re'), '.2f')} R_E (GEO compression: {'YES' if mp.get('geosynchronous_compression') else 'NO'})",
        f"      Shock Characterization: {shock.get('summary', 'N/A')} | dV={format_number(shock.get('delta_speed_kms'), '.1f')} km/s | n2/n1={format_number(shock.get('density_ratio'), '.2f')} | B2/B1={format_number(shock.get('bt_ratio'), '.2f')} | theta_Bn={format_number(shock.get('coplanarity_angle_deg'), '.1f')} deg ({shock.get('normal_status', 'degenerate')})",
        f"      Magnetosphere Coupling: Boyle={format_number(coupling.get('polar_cap_potential_kv'), '.1f')} kV | Akasofu eps={format_number(coupling.get('akasofu_epsilon_gw'), '.1f')} GW | FAC={format_number(coupling.get('fac_activity_index'), '.2f')}/10 | Regime={coupling.get('applicability', 'N/A')}",
        f"      STEREO-A Separation: {format_number(stereo.get('separation_deg'), '+.1f')} deg HEE (0.96 AU)",
    ])
    if isinstance(diag.get("input_sensitivity"), dict):
        for hk, hv in sorted(diag["input_sensitivity"].items()):
            if isinstance(hv, dict):
                lines.append(
                    f"      Input Sensitivity {hk}: Dst [{format_number(hv.get('severe_bound_dst_nt'), '.1f')}, {format_number(hv.get('mild_bound_dst_nt'), '.1f')}] nT (dV={hv.get('delta_speed_kms')}, dBz={hv.get('delta_bz_nt')})"
                )

    raw_evs = evs["events"]
    flare_cls_counts = {"X": 0, "M": 0, "C": 0, "B": 0, "A": 0}
    sig_flares: List[Dict[str, Any]] = []
    for f in raw_evs.get("flares") or []:
        if not isinstance(f, dict):
            continue
        ct = str(f.get("class_type") or "").upper()
        if ct and ct[0] in flare_cls_counts:
            flare_cls_counts[ct[0]] += 1
        if ct.startswith(("X", "M")):
            sig_flares.append(f)

    lines.extend([
        "",
        "-" * 80,
        "                      4. RECENT EVENTS & EXTENDED DONKI CATALOGUE",
        "-" * 80,
        "    SOLAR FLARE TALLY:",
        f"      X-class: {_count_bar(flare_cls_counts['X'])}",
        f"      M-class: {_count_bar(flare_cls_counts['M'])}",
        f"      C-class: {_count_bar(flare_cls_counts['C'])}",
        f"      B-class: {_count_bar(flare_cls_counts['B'])}",
        f"      A-class: {_count_bar(flare_cls_counts['A'])}",
        "    SIGNIFICANT FLARES (M/X):",
    ])
    if sig_flares:
        for f in sig_flares[:10]:
            lines.append(
                f"      {f.get('class_type', 'Flare')} @ {f.get('peak_time') or f.get('begin_time') or 'N/A'} | loc={f.get('source_location') or 'N/A'} | AR={f.get('active_region') or 'N/A'}"
            )
    else:
        lines.append("      No M- or X-class flares recorded in lookback window.")

    lines.extend([
        "",
        "    EXTENDED CCMC DONKI CATALOGUE:",
        f"      CMEs / CMEAnalyses:          {evs['cme_count']} / {len(raw_evs.get('cme_analyses') or [])}",
        f"      Geomagnetic Storms (GST):    {evs['storm_count']}",
        f"      Interplanetary Shocks (IPS): {evs['shock_count']}",
        f"      Solar Energetic Part. (SEP): {evs['sep_count']}",
        f"      High-Speed Streams (HSS):    {len(raw_evs.get('hss') or [])}",
        f"      WSA-Enlil Simulations:       {len(raw_evs.get('wsa_enlil') or [])}",
        f"      Magnetopause Crossings (MPC):{len(raw_evs.get('mpc') or [])}",
        f"      Rad. Belt Enhancem. (RBE):   {len(raw_evs.get('rbe') or [])}",
        f"      DONKI Notifications:         {len(raw_evs.get('notifications') or [])}",
    ])

    if cme_arrivals:
        lines.extend(["", "-" * 80, "                     5. CME ARRIVAL-WINDOW SCREENING", "-" * 80])
        for c in cme_arrivals[:8]:
            geom_sp = (
                c.get("geometry_speed_estimate_kms")
                if is_finite_number(c.get("geometry_speed_estimate_kms"))
                else c.get("v_3d_deprojected_kms")
            )
            v_geom = f" | Geometry-based speed estimate={float(geom_sp):.0f} km/s" if is_finite_number(geom_sp) else ""
            lines.append(
                f"    Launch {str(c.get('start_time', ''))[:16]} | POS={format_number(c.get('speed_kms'), '.0f')} km/s{v_geom} "
                f"| ETA {str(c.get('eta_utc', ''))[:16]} (+/-{c.get('uncertainty_hours', 10):.0f}h) "
                f"| p10..p90: {str(c.get('p10_arrival_utc') or 'N/A')[:16]}..{str(c.get('p90_arrival_utc') or 'N/A')[:16]} | {c.get('method')}"
            )

    if analogs:
        lines.extend(["", "-" * 80, "                        6. HISTORICAL STORM ANALOGS", "-" * 80])
        for item in analogs:
            lines.append(
                f"    * {item.get('name')} ({item.get('date')}) - {item.get('similarity')}% pattern similarity ({', '.join(item.get('compared_features') or [])})"
            )
        lines.append("    Note: Pattern similarity only, not severity equivalence or an impact forecast.")

    f107 = extra.get("f107_latest") or {}
    lines.extend([
        "",
        "-" * 80,
        "                   7. SOLAR ACTIVITY, F10.7 & ACTIVE REGIONS",
        "-" * 80,
        f"    F10.7 cm Radio Flux: {format_number(f107.get('flux'), '.1f')} sfu ({f107.get('time_tag') or 'Unavailable'})",
        "    NOAA Numbered Active Regions:",
    ])
    regions = extra.get("active_regions") or []
    if regions:
        for r in regions[:10]:
            ar_area = f"{format_number(r.get('area'), '.0f')} msh" if r.get("area") is not None else "—"
            mag_raw = str(r.get("mag_class") or "").strip()
            ar_mag = f"{mag_raw:<6s} ({r.get('complexity', 'UNKNOWN')})" if mag_raw else "Unclassified"
            lines.append(
                f"      AR {str(r.get('region') or ''):>5s} {str(r.get('location') or '—'):<7s} area={ar_area} | mag={ar_mag} | C/M/X={format_number(r.get('c_flare_probability'), '.0f')}/{format_number(r.get('m_flare_probability'), '.0f')}/{format_number(r.get('x_flare_probability'), '.0f')}%"
            )
    else:
        lines.append("      Active-region data unavailable.")

    alerts_info = extra.get("swpc_alerts") or {}
    lines.extend([
        "",
        "-" * 80,
        "                       8. ACTIVE ALERTS & INCIDENTS",
        "-" * 80,
        f"    NOAA SWPC Effective Active Alerts: {alerts_info.get('active_count', 0)} (Recent 72h: {alerts_info.get('recent_72h_count', 0)})",
    ])
    for al in (alerts_info.get("active") or [])[:5]:
        msg_line = str(al.get("message") or "").replace("\r", " ").replace("\n", " ")[:180]
        lines.append(f"      [{al.get('issue_datetime')}] {al.get('severity')} {al.get('alert_type')}: {msg_line}")

    lines.extend([
        "",
        "-" * 80,
        "                         9. DATA QUALITY ASSESSMENT",
        "-" * 80,
        f"    Overall Data Quality: {qual['overall_status']} | Required Ready: {'YES' if qual['required_ready'] else 'NO'} | DONKI: {qual['donki_status']}",
        f"    Missing / Issues:     {qual['missing_summary']}",
    ])
    for fd in feeds:
        lines.append(
            f"      {str(fd.get('product')):20s} | {str(fd.get('quality_status')):11s} | product={str(fd.get('product_status')):14s} | valid={fd.get('valid_count', 0)} | ret={fd.get('retrieved_at') or 'N/A'}"
        )

    probs = extra.get("flare_probabilities") or {}
    lines.extend([
        "",
        "-" * 80,
        "                      10. FORECAST & RECOMMENDATIONS",
        "-" * 80,
        "    Kp INDEX FORECAST (3h intervals):",
    ])
    kp_fc = extra.get("kp_forecast_points") or []
    if kp_fc:
        for pt in kp_fc[:12]:
            kv = float(pt.get("value") or 0.0)
            bar_n = min(9, int(round(kv)))
            lines.append(f"      {str(pt.get('target_start') or '')[:16]} [{'#' * bar_n}{'.' * (9 - bar_n)}] Kp={kv:.1f}")
    else:
        lines.append("      Kp forecast unavailable.")

    lines.extend([
        "",
        "    24-HOUR FLARE & PROTON PROBABILITIES:",
        f"      C-class:      {format_percent(probs.get('c_class_1_day'))} {_prob_bar(probs.get('c_class_1_day'))}",
        f"      M-class:      {format_percent(probs.get('m_class_1_day'))} {_prob_bar(probs.get('m_class_1_day'))}",
        f"      X-class:      {format_percent(probs.get('x_class_1_day'))} {_prob_bar(probs.get('x_class_1_day'))}",
        f"      Proton S1+:   {format_percent(probs.get('protons_10mev_1_day'))} {_prob_bar(probs.get('protons_10mev_1_day'))}",
        "",
    ])

    if not exec_sec["available"] or raw_score is None:
        lines.extend([
            "    ASSESSMENT UNAVAILABLE — OPERATIONAL RECOMMENDATIONS SUSPENDED:",
            "      Required monitoring inputs are missing, stale, or invalid.",
            "      Normal operating conditions cannot be confirmed.",
            "      Verify conditions using official NOAA SWPC / NASA CCMC advisories.",
        ])
    else:
        recs: List[str] = []
        rval = float(raw_score)
        if rval >= 80:
            recs.extend([
                "CRITICAL: Consider postponing EVA activities",
                "CRITICAL: Implement radiation protection protocols",
                "CRITICAL: Increase monitoring to 5-minute intervals",
            ])
        elif rval >= 60:
            recs.extend([
                "URGENT: Evaluate EVA risk assessment & radiation exposure",
                "URGENT: Prepare for potential HF radio & GNSS disruptions",
            ])
        elif rval >= 40:
            recs.append("CAUTION: Enhanced monitoring recommended; expect minor disruptions")
        else:
            recs.append("NOMINAL: Continue standard space-weather monitoring operations")
        lines.append("    OPERATIONAL RECOMMENDATIONS:")
        for r in recs:
            lines.append(f"      - {r}")
        lines.append("")
        lines.append("    SYSTEM IMPACT ASSESSMENT:")
        for sys_name, lvl in compute_system_impacts(risk):
            lines.append(f"      {lvl:<10s} | {sys_name}")

    if plates:
        lines.extend(["", "-" * 80, "                          11. FIGURES & IMAGERY PLATES", "-" * 80])
        for idx, p in enumerate(plates, 1):
            pnum = p.plate_number or idx
            lines.append(f"    Plate {pnum:>2d}: {p.title} [{p.category}] -> {p.relative_path} (Obs: {p.observation_time_utc or 'N/A'})")

    lines.extend([
        "",
        "-" * 80,
        "  RESOURCES: https://www.swpc.noaa.gov | https://ccmc.gsfc.nasa.gov/DONKI",
        "=" * 80,
    ])
    return "\n".join(lines) + "\n"
