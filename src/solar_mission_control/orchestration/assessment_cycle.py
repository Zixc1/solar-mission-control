"""Assessment cycle evaluating quality, L1 policy, risk, science diagnostics, and timeline."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence

from solar_mission_control.config.models import AppConfig
from solar_mission_control.core.clock import ensure_utc, utcnow
from solar_mission_control.domain.assessments import RiskAssessment
from solar_mission_control.domain.enums import ProductStatus, TransportStatus
from solar_mission_control.domain.forecasts import ForecastOutlook
from solar_mission_control.domain.provenance import DespikeEdit
from solar_mission_control.domain.quality import DataQualityReport, FeedHealth
from solar_mission_control.domain.solar_events import CME
from solar_mission_control.domain.telemetry import Measurement
from solar_mission_control.observability.metrics import MetricsRegistry
from solar_mission_control.orchestration.acquisition_cycle import AcquiredTelemetry
from solar_mission_control.processing.despiking import despike_solar_wind
from solar_mission_control.processing.finite_numbers import is_finite_number
from solar_mission_control.processing.l1_consensus import L1ConsensusDiagnostics, compute_l1_consensus
from solar_mission_control.processing.l1_selection import L1SourceSelection, select_nowcast_l1_source, select_observation_series
from solar_mission_control.processing.l1_validation import L1FleetValidation, validate_l1_fleet
from solar_mission_control.processing.quality_assessment import assess_data_quality, build_measurements
from solar_mission_control.processing.timestamps import parse_utc_timestamp
from solar_mission_control.reporting.formatting import format_hours_days
from solar_mission_control.providers.stereo.geometry import estimate_cme_geometry_speed, estimate_stereo_a_separation_deg
from solar_mission_control.publication.serialization import json_safe_value
from solar_mission_control.risk.engine import RiskEngine
from solar_mission_control.risk.timeline import build_risk_timeline, compute_risk_trend_24h
from solar_mission_control.risk.trends import compute_trend
from solar_mission_control.science.auroral_screening import estimate_auroral_boundary
from solar_mission_control.science.cme_transit import dbm_transit_hours
from solar_mission_control.science.cme_uncertainty import estimate_cme_arrival_uncertainty
from solar_mission_control.science.coupling import compute_magnetosphere_coupling, dynamic_pressure_npa, newell_coupling
from solar_mission_control.science.historical_analogs import find_nearest_storm_analog, find_storm_analogs
from solar_mission_control.science.huxt_model import run_huxt_solar_wind
from solar_mission_control.science.solar_mach import compute_solar_mach_connectivity
from solar_mission_control.science.magnetopause import shue_magnetopause_standoff
from solar_mission_control.science.operational_context import (
    build_active_region_disc_data,
    build_forecast_vs_observed_audit,
    build_operational_read,
    summarize_geo_electrons,
    summarize_quiet_day_context,
)
from solar_mission_control.science.physics_nowcast import build_physics_nowcast_advisory
from solar_mission_control.science.shock_analysis import detect_interplanetary_shock
from solar_mission_control.storage.database import Database
from solar_mission_control.storage.observation_versions import ObservationVersionRepository
from solar_mission_control.visualization.interactive_series import build_interactive_chart_series


def _flux_to_class(flux: Optional[float]) -> str:
    if not is_finite_number(flux) or float(flux) <= 0:  # type: ignore[arg-type]
        return "N/A"
    f = float(flux)  # type: ignore[arg-type]
    if f >= 1e-4:
        return f"X{f / 1e-4:.1f}"
    if f >= 1e-5:
        return f"M{f / 1e-5:.1f}"
    if f >= 1e-6:
        return f"C{f / 1e-6:.1f}"
    if f >= 1e-7:
        return f"B{f / 1e-7:.1f}"
    return f"A{f / 1e-8:.1f}"


def _r_scale(flux: Optional[float]) -> tuple[int, str]:
    if not is_finite_number(flux):
        return 0, "R0 (None)"
    f = float(flux)  # type: ignore[arg-type]
    if f >= 2e-3:
        return 5, "R5 (Extreme)"
    if f >= 1e-3:
        return 4, "R4 (Severe)"
    if f >= 1e-4:
        return 3, "R3 (Strong)"
    if f >= 5e-5:
        return 2, "R2 (Moderate)"
    if f >= 1e-5:
        return 1, "R1 (Minor)"
    return 0, "R0 (None)"


def _s_scale(flux_10mev: Optional[float]) -> tuple[int, str]:
    if not is_finite_number(flux_10mev):
        return 0, "S0 (None)"
    v = float(flux_10mev)  # type: ignore[arg-type]
    for thresh, lvl, label in (
        (100000.0, 5, "S5 (Extreme)"),
        (10000.0, 4, "S4 (Severe)"),
        (1000.0, 3, "S3 (Strong)"),
        (100.0, 2, "S2 (Moderate)"),
        (10.0, 1, "S1 (Minor)"),
    ):
        if v >= thresh:
            return lvl, label
    return 0, "S0 (None)"


def _g_scale(kp: Optional[float]) -> tuple[int, str]:
    if not is_finite_number(kp):
        return 0, "G0 (None)"
    v = float(kp)  # type: ignore[arg-type]
    for thresh, lvl, label in (
        (9.0, 5, "G5 (Extreme)"),
        (8.0, 4, "G4 (Severe)"),
        (7.0, 3, "G3 (Strong)"),
        (6.0, 2, "G2 (Moderate)"),
        (5.0, 1, "G1 (Minor)"),
    ):
        if v >= thresh:
            return lvl, label
    return 0, "G0 (None)"


def _compute_cme_arrivals(acquired: AcquiredTelemetry, now: datetime) -> List[Dict[str, Any]]:
    raw_cmes = (acquired.events or {}).get("cmes") or []
    if not raw_cmes:
        return []
    out: List[Dict[str, Any]] = []
    enlil_sims = (acquired.events or {}).get("wsa_enlil") or []
    for raw in raw_cmes:
        if not isinstance(raw, dict):
            continue
        sp = raw.get("speed_kms")
        start_dt = parse_utc_timestamp(raw.get("start_time"))
        if start_dt is None or not is_finite_number(sp) or float(sp) <= 0.0:
            continue
        earth = bool(raw.get("is_earth_directed", False))
        lon = raw.get("longitude_deg")
        if is_finite_number(lon) and -45.0 <= float(lon) <= 45.0:
            earth = True
        if not earth:
            continue
        est_dt = parse_utc_timestamp(raw.get("estimated_arrival"))
        raw_id = str(raw.get("activity_id") or "").strip()
        if est_dt is None and enlil_sims:
            for sim in enlil_sims:
                if not isinstance(sim, dict) or not sim.get("estimated_shock_arrival_time"):
                    continue
                sim_ids = [str(cid).strip() for cid in (sim.get("cmeIDs") or ()) if cid]
                matched = bool(raw_id and raw_id in sim_ids)
                if not matched and not sim_ids:
                    sim_start = parse_utc_timestamp(sim.get("startTime") or sim.get("modelCompletionTime"))
                    if sim_start is not None and abs((sim_start - start_dt).total_seconds()) <= 21600:
                        matched = True
                if not matched:
                    continue
                cand = parse_utc_timestamp(sim.get("estimated_shock_arrival_time"))
                if cand is not None and cand >= start_dt:
                    est_dt = cand
                    break
        cme_obj = CME(
            activity_id=str(raw.get("activity_id") or ""),
            start_time=start_dt,
            speed_kms=float(sp),
            half_angle_deg=float(raw["half_angle_deg"]) if is_finite_number(raw.get("half_angle_deg")) else None,
            latitude_deg=float(raw["latitude_deg"]) if is_finite_number(raw.get("latitude_deg")) else None,
            longitude_deg=float(lon) if is_finite_number(lon) else None,
            cme_type=str(raw.get("cme_type") or ""),
            is_earth_directed=True,
            estimated_arrival=est_dt,
        )
        if est_dt is not None:
            eta_dt = est_dt
            unc_h, method = 6.0, "DONKI/WSA-Enlil arrival"
        else:
            transit_h = dbm_transit_hours(float(sp))
            eta_dt = start_dt + timedelta(hours=transit_h)
            unc_h = 8.0 if float(sp) >= 1500.0 else (10.0 if float(sp) >= 900.0 else 14.0)
            method = "Drag-based screening estimate"
        dist = estimate_cme_arrival_uncertainty(cme_obj, n_samples=120, seed=42)
        deproj = estimate_cme_geometry_speed(cme_obj)
        geom_speed = deproj.get("geometry_speed_estimate_kms") if deproj else None
        transit_hours = round((eta_dt - start_dt).total_seconds() / 3600.0, 2)
        hours_until = round((eta_dt - now).total_seconds() / 3600.0, 1)
        out.append({
            "activity_id": cme_obj.activity_id,
            "start_time": start_dt.isoformat(),
            "speed_kms": round(float(sp), 1),
            "half_angle_deg": cme_obj.half_angle_deg,
            "longitude_deg": cme_obj.longitude_deg,
            "latitude_deg": cme_obj.latitude_deg,
            "geometry_speed_estimate_kms": geom_speed,
            "v_3d_deprojected_kms": geom_speed,
            "stereo_a_separation_deg": deproj.get("stereo_a_separation_deg") if deproj else None,
            "eta_geometry_utc": deproj.get("eta_geometry_utc") if deproj else None,
            "eta_3d_utc": deproj.get("eta_3d_utc") if deproj else None,
            "eta_utc": eta_dt.isoformat(),
            "lower_utc": (eta_dt - timedelta(hours=unc_h)).isoformat(),
            "upper_utc": (eta_dt + timedelta(hours=unc_h)).isoformat(),
            "uncertainty_hours": unc_h,
            "transit_hours": transit_hours,
            "hours_until_arrival": hours_until,
            "method": method,
            "p10_arrival_utc": dist.p10_arrival_utc if dist else None,
            "p90_arrival_utc": dist.p90_arrival_utc if dist else None,
            "p10_transit_hours": dist.p10_transit_hours if dist else None,
            "p90_transit_hours": dist.p90_transit_hours if dist else None,
        })
    out.sort(key=lambda item: item["start_time"])
    return out


def _build_threats(
    *,
    acquired: AcquiredTelemetry,
    measurements: Dict[str, Measurement],
    outlook: ForecastOutlook,
    l1_val: L1FleetValidation,
    cme_arrivals: Sequence[Dict[str, Any]],
    now: datetime,
) -> List[str]:
    threats: List[str] = []
    cutoff_24h = now - timedelta(hours=24)
    flares = (acquired.events or {}).get("flares") or []
    x_flares = [
        f for f in flares
        if isinstance(f, dict)
        and str(f.get("class_type") or "").upper().startswith("X")
        and (parse_utc_timestamp(f.get("begin_time") or f.get("peak_time")) or cutoff_24h) >= cutoff_24h
    ]
    if x_flares:
        threats.append(f"{len(x_flares)} X-class flare(s) in past 24 hours")

    upcoming_cmes = sorted(
        (
            cme for cme in cme_arrivals
            if is_finite_number(cme.get("hours_until_arrival")) and 0.0 < float(cme["hours_until_arrival"]) <= 120.0
        ),
        key=lambda cme: float(cme["hours_until_arrival"]),
    )
    for cme in upcoming_cmes:
        h = float(cme["hours_until_arrival"])
        dur = format_hours_days(h)
        v_geom = (
            cme.get("geometry_speed_estimate_kms")
            if is_finite_number(cme.get("geometry_speed_estimate_kms"))
            else cme.get("v_3d_deprojected_kms")
        )
        if is_finite_number(v_geom):
            threats.append(
                f"Earth-directed CME — ETA in ~{dur} "
                f"(POS {int(round(float(cme['speed_kms'])))} km/s | Geometry-based speed estimate {int(round(float(v_geom)))} km/s)"
            )
        else:
            threats.append(
                f"Earth-directed CME — ETA in ~{dur} ({int(round(float(cme['speed_kms'])))} km/s)"
            )

    p10 = measurements["proton_flux_10mev"].value
    if is_finite_number(p10) and float(p10) >= 10.0:  # type: ignore[arg-type]
        s_num, _ = _s_scale(p10)
        threats.append(f"Elevated proton flux: {float(p10):.1f} pfu (S{s_num} storm)")  # type: ignore[arg-type]

    kp_val = measurements["kp"].value
    if is_finite_number(kp_val) and float(kp_val) >= 5.0:  # type: ignore[arg-type]
        g_num, _ = _g_scale(kp_val)
        threats.append(f"Active geomagnetic storm: Kp={float(kp_val):.1f} (G{g_num})")  # type: ignore[arg-type]

    if outlook.available and is_finite_number(outlook.peak_kp) and float(outlook.peak_kp) >= 5.0:  # type: ignore[arg-type]
        g_fc, _ = _g_scale(outlook.peak_kp)
        threats.append(f"Forecast geomagnetic activity: peak Kp={float(outlook.peak_kp):.1f} (G{g_fc})")  # type: ignore[arg-type]

    sp = measurements["solar_wind_speed"].value
    bz = measurements["imf_bz"].value
    if is_finite_number(sp) and float(sp) >= 600.0:  # type: ignore[arg-type]
        threats.append(f"High-speed solar wind stream: {float(sp):.0f} km/s")  # type: ignore[arg-type]
    if is_finite_number(bz) and float(bz) <= -10.0:  # type: ignore[arg-type]
        threats.append(f"Strongly southward IMF: Bz={float(bz):+.1f} nT")  # type: ignore[arg-type]

    for key, label in (("shocks", "Interplanetary Shock (IPS)"), ("seps", "Solar Energetic Particle (SEP)"), ("hss", "High-Speed Stream (HSS)")):
        items = (acquired.events or {}).get(key) or []
        recent = [
            it for it in items
            if isinstance(it, dict) and (parse_utc_timestamp(it.get("event_time")) or datetime.min.replace(tzinfo=timezone.utc)) >= cutoff_24h
        ]
        if recent:
            threats.append(f"DONKI {label} active ({len(recent)} event(s) in past 24h)")

    if l1_val.divergence_detected:
        threats.append(f"L1 fleet divergence detected across active spacecraft (recommended: {l1_val.recommended_source})")
    return threats


@dataclass
class AssessmentOutput:
    measurements: Dict[str, Measurement]
    quality: DataQualityReport
    risk: RiskAssessment
    outlook: ForecastOutlook
    l1_validation: L1FleetValidation
    l1_consensus: L1ConsensusDiagnostics
    nowcast_l1_selection: L1SourceSelection
    cleaned_solar_wind: List[Any]
    despike_edits: List[DespikeEdit]
    diagnostics: Dict[str, Any]
    timeline: List[Dict[str, Any]]


class AssessmentCycle:
    """Computes outage-safe operational assessment cleanly separated from acquisition & rendering."""

    def __init__(self, config: AppConfig, db: Optional[Database] = None, metrics: Optional[MetricsRegistry] = None) -> None:
        self.config = config
        self.ver_repo = ObservationVersionRepository(db) if db is not None else None
        self.metrics = metrics
        self._last_l1_source: Optional[str] = None

    def run(
        self,
        acquired: AcquiredTelemetry,
        *,
        reference_time: Optional[datetime] = None,
    ) -> AssessmentOutput:
        now = ensure_utc(reference_time) if reference_time is not None else utcnow()
        cleaned_sw, edits = (
            despike_solar_wind(acquired.solar_wind)
            if self.config.l1_policy.despike_enabled
            else (list(acquired.solar_wind), [])
        )
        if edits and self.ver_repo is not None:
            self.ver_repo.save_despike_edits(edits, recorded_at=now)

        l1_val = validate_l1_fleet(
            cleaned_sw,
            window_minutes=30,
            max_staleness_seconds=self.config.l1_policy.max_staleness_seconds,
            reference_time=now,
        )
        obs_sw, obs_sel = select_observation_series(
            cleaned_sw,
            l1_val,
            policy=self.config.l1_policy.observation_policy,
            max_staleness_seconds=self.config.risk.max_solar_wind_age_seconds,
            reference_time=now,
        )
        nowcast_sel = select_nowcast_l1_source(l1_val)
        l1_cons = compute_l1_consensus(l1_val)

        if self.metrics is not None:
            if self._last_l1_source is not None and nowcast_sel.selected_source != self._last_l1_source:
                self.metrics.inc("l1_source_switches_total")
            self._last_l1_source = nowcast_sel.selected_source

        measurements = build_measurements(
            xray=acquired.xray,
            protons=acquired.protons,
            solar_wind=obs_sw,
            kp=acquired.kp,
            dst=acquired.dst,
            risk_cfg=self.config.risk,
            despike_edits=edits,
            reference_time=now,
        )
        if self.metrics is not None:
            for k, m in measurements.items():
                self.metrics.set_measurement_age(k, m.age_seconds)

        feeds = {
            k: FeedHealth(
                product=k,
                provider=r.provider,
                transport_status=r.transport_status.value,
                product_status=r.product_status.value,
                quality_status=(
                    "VALID"
                    if r.ok
                    else (
                        "QUIET"
                        if (
                            r.provider == "donki"
                            and r.transport_status == TransportStatus.OK
                            and r.product_status == ProductStatus.EMPTY
                        )
                        else "UNAVAILABLE"
                    )
                ),
                valid_count=r.valid_count,
                invalid_count=r.invalid_count,
                retrieved_at=r.retrieved_at,
                provider_issued_at=r.provider_issued_at,
                payload_hash=r.payload_hash,
                error=r.error,
            )
            for k, r in acquired.product_results.items()
        }
        quality = assess_data_quality(
            measurements,
            self.config.risk.required_components,
            donki_status=acquired.donki_status,
            donki_endpoints=acquired.donki_endpoints,
            despike_edits_count=len(edits),
            feeds=feeds,
        )
        risk, outlook = RiskEngine(self.config.risk).assess(
            measurements,
            kp_forecasts=acquired.kp_forecasts,
            probabilities=acquired.probabilities,
            l1_source_policy={
                "observation_policy": self.config.l1_policy.observation_policy,
                "observation_source": obs_sel.selected_source,
                "observation_selection_reason": obs_sel.selection_reason,
                "nowcast_policy": self.config.l1_policy.nowcast_policy,
                "nowcast_source": nowcast_sel.selected_source,
                "nowcast_selection_reason": nowcast_sel.selection_reason,
            },
        )

        sp = measurements["solar_wind_speed"].value
        dn = measurements["solar_wind_density"].value
        bz = measurements["imf_bz"].value
        by = None
        temp = None
        for row in reversed(obs_sw):
            if by is None and is_finite_number(row.by):
                by = float(row.by)
            if temp is None and is_finite_number(row.temperature):
                temp = float(row.temperature)
            if by is not None and temp is not None:
                break
        kp_val = measurements["kp"].value
        dst_val = measurements["dst"].value
        xr_val = measurements["xray_flux"].value
        p10_val = measurements["proton_flux_10mev"].value
        pdyn = dynamic_pressure_npa(sp, dn)
        newell = newell_coupling(sp, by if by is not None else 0.0, bz)

        timeline = build_risk_timeline(
            acquired.xray,
            acquired.protons,
            obs_sw,
            acquired.kp,
            self.config.risk,
            kp_forecasts=acquired.kp_forecasts,
            probabilities=acquired.probabilities,
            reference_time=now,
        )
        cme_arrivals = _compute_cme_arrivals(acquired, now)
        auroral_now = estimate_auroral_boundary(kp_val).to_dict()
        if outlook.available and is_finite_number(outlook.peak_kp):
            auroral_fc = estimate_auroral_boundary(outlook.peak_kp).to_dict()
            auroral_now["forecast_peak_lat_deg"] = auroral_fc.get("equatorward_geomag_lat_deg")
            auroral_now["forecast_visibility_band"] = auroral_fc.get("visibility_band")

        xr_24h = [
            float(x.flux_long) for x in acquired.xray
            if (now - ensure_utc(x.timestamp)).total_seconds() <= 86400 and is_finite_number(x.flux_long) and x.flux_long > 0
        ]
        pr_50 = next((float(p.flux_50mev) for p in reversed(acquired.protons) if is_finite_number(p.flux_50mev)), None)
        pr_100 = next((float(p.flux_100mev) for p in reversed(acquired.protons) if is_finite_number(p.flux_100mev)), None)
        pr_72h = [
            float(p.flux_10mev) for p in acquired.protons
            if (now - ensure_utc(p.timestamp)).total_seconds() <= 259200 and is_finite_number(p.flux_10mev)
        ]
        kp_24h = [
            float(k.kp) for k in acquired.kp
            if (now - ensure_utc(k.timestamp)).total_seconds() <= 86400 and is_finite_number(k.kp)
        ]

        r_num, r_str = _r_scale(xr_val)
        s_num, s_str = _s_scale(p10_val)
        g_num, g_str = _g_scale(kp_val)
        if is_finite_number(bz) and is_finite_number(sp) and float(bz) <= -10.0 and float(sp) >= 500.0:  # type: ignore[arg-type]
            geo_eff = "High"
        elif (is_finite_number(bz) and float(bz) <= -5.0) or (is_finite_number(sp) and float(sp) >= 450.0):  # type: ignore[arg-type]
            geo_eff = "Moderate"
        elif is_finite_number(bz) and float(bz) < 0.0:  # type: ignore[arg-type]
            geo_eff = "Low"
        elif is_finite_number(bz) or is_finite_number(sp):
            geo_eff = "Very Low"
        else:
            geo_eff = "Unknown"

        f107_latest: Dict[str, Any] = {}
        if acquired.f107_cycle:
            f107_latest = dict(acquired.f107_cycle[-1])
        elif acquired.f107:
            f107_latest = dict(acquired.f107[-1])

        spark_rows = sorted(obs_sw, key=lambda r: r.timestamp)[-360:]
        l1_sparkline = {
            "labels": [ensure_utc(r.timestamp).strftime("%H:%M") for r in spark_rows],
            "timestamps": [ensure_utc(r.timestamp).isoformat() for r in spark_rows],
            "speed": [round(float(r.speed), 1) if is_finite_number(r.speed) else None for r in spark_rows],
            "bz": [round(float(r.bz), 2) if is_finite_number(r.bz) else None for r in spark_rows],
            "bt": [round(float(r.bt), 2) if is_finite_number(r.bt) else None for r in spark_rows],
            "density": [round(float(r.density), 2) if is_finite_number(r.density) else None for r in spark_rows],
        }

        alerts_cls = acquired.swpc_alerts_classified or {"active": [], "recent_72h": [], "historical": [], "active_count": 0, "recent_72h_count": 0, "by_severity": {}}
        prob_row = dict(acquired.probabilities[0]) if acquired.probabilities else {}
        trend_info = compute_risk_trend_24h(timeline)
        chart_series = build_interactive_chart_series(
            xray=acquired.xray,
            protons=acquired.protons,
            solar_wind=obs_sw,
            kp=acquired.kp,
            kp_forecasts=acquired.kp_forecasts,
            dst=acquired.dst,
            timeline=timeline,
            f107_rows=acquired.f107_cycle or acquired.f107,
            active_regions=acquired.active_regions,
            events=acquired.events,
            cme_arrivals=cme_arrivals,
            risk=risk,
            risk_cfg=self.config.risk,
            trend_info=trend_info,
        )

        mp_dict = shue_magnetopause_standoff(pdyn, bz).to_dict()
        shock_dict = detect_interplanetary_shock(obs_sw).to_dict()
        coup_dict = compute_magnetosphere_coupling(obs_sw, kp_val)
        geo_electrons = summarize_geo_electrons(
            acquired.electrons,
            now,
            max_age_seconds=self.config.risk.max_proton_age_seconds,
        )
        phys_nowcast = build_physics_nowcast_advisory(
            obs_sw,
            coupling=coup_dict,
            magnetopause=mp_dict,
            shock=shock_dict,
            auroral=auroral_now,
            xray_flux_long=xr_val,
            proton_10mev=p10_val,
            electron_2mev_pfu=geo_electrons.get("flux_2mev_pfu"),
            kp=kp_val,
            reference_time=now,
        )
        huxt_dict = run_huxt_solar_wind(obs_sw, reference_time=now, cmes=cme_arrivals)
        ar_disc = build_active_region_disc_data(acquired.active_regions)
        solar_mach_dict = compute_solar_mach_connectivity(
            sp,
            reference_time=now,
            active_regions_disc=ar_disc,
            cme_arrivals=cme_arrivals,
        )
        quiet_context = summarize_quiet_day_context(acquired.events, xr_val, now)
        forecast_audit = build_forecast_vs_observed_audit(
            acquired.kp, acquired.kp_forecasts, acquired.probabilities, acquired.events, now
        )
        operational_read = build_operational_read(
            measurements=measurements,
            l1_source=obs_sel.selected_source,
            l1_reason=obs_sel.selection_reason,
            ar_disc=ar_disc,
            physics_nowcast=phys_nowcast,
            cme_arrivals=cme_arrivals,
            geo_electrons=geo_electrons,
            swpc_alerts_active=alerts_cls.get("active") or (),
            risk=risk,
        )
        l1_sparkline["lead_time_minutes"] = (phys_nowcast.get("propagation") or {}).get("lead_time_minutes")
        l1_sparkline["l1_source"] = obs_sel.selected_source

        diagnostics = json_safe_value({
            "magnetopause": mp_dict,
            "shock": shock_dict,
            "auroral": auroral_now,
            "coupling": coup_dict,
            "physics_nowcast": phys_nowcast,
            "huxt_solar_wind": huxt_dict,
            "solar_mach": solar_mach_dict,
            "geo_electrons": geo_electrons,
            "operational_read": operational_read,
            "quiet_context": quiet_context,
            "forecast_audit": forecast_audit,
            "active_region_disc": ar_disc,
            "storm_analog": find_nearest_storm_analog(kp_val, dst_val, sp),
            "storm_analogs": find_storm_analogs(kp_val, dst_val, sp, bz, top_n=3),
            "stereo_geometry": {
                "separation_deg": round(estimate_stereo_a_separation_deg(now), 2),
                "heliocentric_distance_au": 0.96,
            },
            "cme_arrivals": cme_arrivals,
            "risk_trend_24h": trend_info,
            "threats": _build_threats(
                acquired=acquired,
                measurements=measurements,
                outlook=outlook,
                l1_val=l1_val,
                cme_arrivals=cme_arrivals,
                now=now,
            ),
            "unavailable_plates": list(acquired.unavailable_plates or []),
            "chart_series": chart_series,
            "conditions_extra": {
                "xray_class": _flux_to_class(xr_val),
                "r_scale": r_num,
                "r_scale_label": r_str,
                "xray_peak_24h_class": _flux_to_class(max(xr_24h)) if xr_24h else "N/A",
                "xray_peak_24h": max(xr_24h) if xr_24h else None,
                "xray_avg_24h": (sum(xr_24h) / len(xr_24h)) if xr_24h else None,
                "xray_trend": compute_trend([float(x.flux_long) if is_finite_number(x.flux_long) else None for x in acquired.xray[-60:]]),
                "s_scale": s_num,
                "s_scale_label": s_str,
                "proton_50mev": pr_50,
                "proton_100mev": pr_100,
                "proton_72h_peak": max(pr_72h) if pr_72h else None,
                "proton_storm_active": bool(is_finite_number(p10_val) and float(p10_val) >= 10.0),  # type: ignore[arg-type]
                "solar_wind_temperature": temp,
                "dynamic_pressure_npa": round(pdyn, 2) if is_finite_number(pdyn) else None,
                "newell_coupling": round(newell, 1) if is_finite_number(newell) else None,
                "geoeffectiveness": geo_eff,
                "g_scale": g_num,
                "g_scale_label": g_str,
                "ap_estimate": int(round(float(kp_val) ** 2.5)) if is_finite_number(kp_val) and float(kp_val) > 0 else (0 if is_finite_number(kp_val) else None),  # type: ignore[arg-type]
                "kp_24h_max": max(kp_24h) if kp_24h else None,
                "kp_24h_min": min(kp_24h) if kp_24h else None,
                "f107_latest": f107_latest,
                "active_regions": list(acquired.active_regions[:12]),
                "flare_probabilities": {
                    "c_class_1_day": prob_row.get("c_class_1_day"),
                    "m_class_1_day": prob_row.get("m_flare_1_day") or prob_row.get("m_class_1_day"),
                    "x_class_1_day": prob_row.get("x_class_1_day"),
                    "protons_10mev_1_day": prob_row.get("protons_10mev_1_day"),
                },
                "kp_forecast_points": [
                    {"target_start": pt.target_start, "value": pt.value}
                    for pt in acquired.kp_forecasts[:12]
                ],
                "swpc_alerts": {
                    "active_count": alerts_cls.get("active_count", 0),
                    "recent_72h_count": alerts_cls.get("recent_72h_count", 0),
                    "by_severity": alerts_cls.get("by_severity", {}),
                    "radio_bursts": alerts_cls.get("radio_bursts") or {},
                    "active": (alerts_cls.get("active") or [])[:10],
                    "recent_72h": (alerts_cls.get("recent_72h") or [])[:15],
                },
                "l1_sparkline": l1_sparkline,
            },
        })

        return AssessmentOutput(
            measurements=measurements,
            quality=quality,
            risk=risk,
            outlook=outlook,
            l1_validation=l1_val,
            l1_consensus=l1_cons,
            nowcast_l1_selection=nowcast_sel,
            cleaned_solar_wind=cleaned_sw,
            despike_edits=edits,
            diagnostics=diagnostics,
            timeline=timeline,
        )
