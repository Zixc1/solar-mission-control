"""Unified quality assessment building provenance-rich Measurements and DataQualityReport."""

from __future__ import annotations

from datetime import datetime
from typing import Dict, List, Optional, Sequence, Tuple

from solar_mission_control.config.models import RiskConfig
from solar_mission_control.core.clock import ensure_utc, utcnow
from solar_mission_control.domain.enums import QualityStatus
from solar_mission_control.domain.provenance import DespikeEdit
from solar_mission_control.domain.quality import DataQualityReport, FeedHealth
from solar_mission_control.domain.telemetry import (
    DstObservation,
    KpObservation,
    Measurement,
    ProtonData,
    SolarWindData,
    XRayData,
)
from solar_mission_control.domain.units import MEASUREMENT_SPECS
from solar_mission_control.processing.finite_numbers import is_finite_number
from solar_mission_control.processing.freshness import evaluate_freshness
from solar_mission_control.processing.timestamps import timestamp_iso


def _despike_flags(edits: Sequence[DespikeEdit], source: str, obs_iso: Optional[str]) -> Tuple[str, ...]:
    if not obs_iso:
        return ()
    flags = [
        f"DESPIKED:{e.field_name}"
        for e in edits
        if e.source == source and e.observation_time == obs_iso
    ]
    return tuple(sorted(set(flags)))


def build_measurements(
    *,
    xray: Sequence[XRayData],
    protons: Sequence[ProtonData],
    solar_wind: Sequence[SolarWindData],
    kp: Sequence[KpObservation],
    dst: Sequence[DstObservation],
    risk_cfg: RiskConfig,
    despike_edits: Sequence[DespikeEdit] = (),
    reference_time: Optional[datetime] = None,
) -> Dict[str, Measurement]:
    """Construct provenance-bearing Measurement records for every displayed telemetry quantity."""
    now = ensure_utc(reference_time) if reference_time is not None else utcnow()
    out: Dict[str, Measurement] = {}

    # 1. X-ray (long channel primary)
    xr_valid = [x for x in xray if is_finite_number(x.flux_long)]
    if xr_valid:
        latest_xr = max(xr_valid, key=lambda x: x.timestamp)
        fr = evaluate_freshness(latest_xr.timestamp, risk_cfg.max_xray_age_seconds, now)
        spec = MEASUREMENT_SPECS["xray_flux_long"]
        xr_flags: List[str] = []
        if not is_finite_number(latest_xr.flux_short):
            xr_flags.append("MISSING_SHORT_CHANNEL")
        if float(latest_xr.flux_long) <= 0.0:
            xr_flags.append("NON_POSITIVE_FLUX")
            xr_status = QualityStatus.INVALID.value
        else:
            xr_status = fr.status.value
        out["xray_flux"] = Measurement(
            name="xray_flux",
            value=float(latest_xr.flux_long),
            units=spec.unit,
            source=latest_xr.satellite,
            product="xray",
            observation_time=timestamp_iso(latest_xr.timestamp),
            retrieved_at=latest_xr.retrieved_at,
            provider_issued_at=latest_xr.provider_issued_at,
            coordinate_frame=spec.coordinate_frame,
            quality_status=xr_status,
            quality_flags=tuple(xr_flags),
            age_seconds=fr.age_seconds,
            payload_hash=latest_xr.payload_hash,
        )
    else:
        spec = MEASUREMENT_SPECS["xray_flux_long"]
        has_any_xr = bool(xray)
        out["xray_flux"] = Measurement(
            name="xray_flux",
            value=None,
            units=spec.unit,
            source="GOES",
            product="xray",
            observation_time=timestamp_iso(xray[-1].timestamp) if has_any_xr else None,
            retrieved_at=xray[-1].retrieved_at if has_any_xr else None,
            coordinate_frame=spec.coordinate_frame,
            quality_status=QualityStatus.INVALID.value if has_any_xr else QualityStatus.UNAVAILABLE.value,
            quality_flags=("MISSING_LONG_CHANNEL",) if has_any_xr else ("NO_DATA",),
        )

    # 2. Protons (>=10 MeV primary)
    pr_valid = [p for p in protons if is_finite_number(p.flux_10mev)]
    spec_p = MEASUREMENT_SPECS["proton_flux_10mev"]
    if pr_valid:
        latest_pr = max(pr_valid, key=lambda p: p.timestamp)
        fr = evaluate_freshness(latest_pr.timestamp, risk_cfg.max_proton_age_seconds, now)
        out["proton_flux_10mev"] = Measurement(
            name="proton_flux_10mev",
            value=float(latest_pr.flux_10mev),
            units=spec_p.unit,
            source=latest_pr.satellite,
            product="protons",
            observation_time=timestamp_iso(latest_pr.timestamp),
            retrieved_at=latest_pr.retrieved_at,
            provider_issued_at=latest_pr.provider_issued_at,
            coordinate_frame=spec_p.coordinate_frame,
            quality_status=fr.status.value,
            age_seconds=fr.age_seconds,
            payload_hash=latest_pr.payload_hash,
        )
    else:
        has_any_pr = bool(protons)
        out["proton_flux_10mev"] = Measurement(
            name="proton_flux_10mev",
            value=None,
            units=spec_p.unit,
            source="GOES",
            product="protons",
            observation_time=timestamp_iso(protons[-1].timestamp) if has_any_pr else None,
            retrieved_at=protons[-1].retrieved_at if has_any_pr else None,
            coordinate_frame=spec_p.coordinate_frame,
            quality_status=QualityStatus.INVALID.value if has_any_pr else QualityStatus.UNAVAILABLE.value,
            quality_flags=("MISSING_10MEV_CHANNEL",) if has_any_pr else ("NO_DATA",),
        )

    # 3. Solar Wind (per-channel latest finite selection so mag-only rows don't invalidate plasma)
    if solar_wind:
        latest_any = max(solar_wind, key=lambda s: s.timestamp)
        for m_key, spec_key, attr in (
            ("solar_wind_speed", "solar_wind_speed", "speed"),
            ("solar_wind_density", "solar_wind_density", "density"),
            ("imf_bz", "imf_bz", "bz"),
            ("imf_bt", "imf_bt", "bt"),
        ):
            spec = MEASUREMENT_SPECS[spec_key]
            valid_rows = [s for s in solar_wind if is_finite_number(getattr(s, attr))]
            if valid_rows:
                latest_ch = max(valid_rows, key=lambda s: s.timestamp)
                fr = evaluate_freshness(latest_ch.timestamp, risk_cfg.max_solar_wind_age_seconds, now)
                obs_iso = timestamp_iso(latest_ch.timestamp)
                dflags = _despike_flags(despike_edits, latest_ch.source, obs_iso)
                out[m_key] = Measurement(
                    name=m_key,
                    value=float(getattr(latest_ch, attr)),
                    units=spec.unit,
                    source=latest_ch.source,
                    product="solar_wind",
                    observation_time=obs_iso,
                    retrieved_at=latest_ch.retrieved_at,
                    provider_issued_at=latest_ch.provider_issued_at,
                    coordinate_frame=spec.coordinate_frame,
                    quality_status=fr.status.value,
                    quality_flags=dflags,
                    age_seconds=fr.age_seconds,
                    payload_hash=latest_ch.payload_hash,
                )
            else:
                fr_any = evaluate_freshness(latest_any.timestamp, risk_cfg.max_solar_wind_age_seconds, now)
                obs_iso_any = timestamp_iso(latest_any.timestamp)
                dflags_any = _despike_flags(despike_edits, latest_any.source, obs_iso_any)
                out[m_key] = Measurement(
                    name=m_key,
                    value=None,
                    units=spec.unit,
                    source=latest_any.source,
                    product="solar_wind",
                    observation_time=obs_iso_any,
                    retrieved_at=latest_any.retrieved_at,
                    provider_issued_at=latest_any.provider_issued_at,
                    coordinate_frame=spec.coordinate_frame,
                    quality_status=QualityStatus.INVALID.value,
                    quality_flags=dflags_any + ("NON_FINITE",),
                    age_seconds=fr_any.age_seconds,
                    payload_hash=latest_any.payload_hash,
                )
    else:
        for m_key, spec_key in (
            ("solar_wind_speed", "solar_wind_speed"),
            ("solar_wind_density", "solar_wind_density"),
            ("imf_bz", "imf_bz"),
            ("imf_bt", "imf_bt"),
        ):
            spec = MEASUREMENT_SPECS[spec_key]
            out[m_key] = Measurement(
                name=m_key,
                value=None,
                units=spec.unit,
                source="L1",
                product="solar_wind",
                observation_time=None,
                retrieved_at=None,
                coordinate_frame=spec.coordinate_frame,
                quality_status=QualityStatus.UNAVAILABLE.value,
                quality_flags=("NO_DATA",),
            )

    # 4. Kp
    kp_valid = [k for k in kp if is_finite_number(k.kp)]
    spec_kp = MEASUREMENT_SPECS["kp_index"]
    if kp_valid:
        latest_kp = max(kp_valid, key=lambda k: k.timestamp)
        fr = evaluate_freshness(latest_kp.timestamp, risk_cfg.max_kp_age_seconds, now)
        out["kp"] = Measurement(
            name="kp",
            value=float(latest_kp.kp),
            units=spec_kp.unit,
            source=latest_kp.source,
            product="kp",
            observation_time=timestamp_iso(latest_kp.timestamp),
            retrieved_at=latest_kp.retrieved_at,
            provider_issued_at=latest_kp.provider_issued_at,
            first_seen_at=latest_kp.first_seen_at,
            coordinate_frame=spec_kp.coordinate_frame,
            quality_status=fr.status.value,
            age_seconds=fr.age_seconds,
            payload_hash=latest_kp.payload_hash,
        )
    else:
        out["kp"] = Measurement(
            name="kp",
            value=None,
            units=spec_kp.unit,
            source="NOAA_SWPC",
            product="kp",
            observation_time=None,
            retrieved_at=None,
            coordinate_frame=spec_kp.coordinate_frame,
            quality_status=QualityStatus.UNAVAILABLE.value,
            quality_flags=("NO_DATA",),
        )

    # 5. Dst (context-only for observation risk)
    dst_valid = [d for d in dst if is_finite_number(d.dst)]
    spec_dst = MEASUREMENT_SPECS["dst_index"]
    if dst_valid:
        latest_dst = max(dst_valid, key=lambda d: d.timestamp)
        fr = evaluate_freshness(latest_dst.timestamp, risk_cfg.max_dst_age_seconds, now)
        out["dst"] = Measurement(
            name="dst",
            value=float(latest_dst.dst),
            units=spec_dst.unit,
            source=latest_dst.source,
            product="dst",
            observation_time=timestamp_iso(latest_dst.timestamp),
            retrieved_at=latest_dst.retrieved_at,
            provider_issued_at=latest_dst.provider_issued_at,
            first_seen_at=latest_dst.first_seen_at,
            coordinate_frame=spec_dst.coordinate_frame,
            quality_status=fr.status.value,
            age_seconds=fr.age_seconds,
            payload_hash=latest_dst.payload_hash,
        )
    else:
        out["dst"] = Measurement(
            name="dst",
            value=None,
            units=spec_dst.unit,
            source="KYOTO_SWPC",
            product="dst",
            observation_time=None,
            retrieved_at=None,
            coordinate_frame=spec_dst.coordinate_frame,
            quality_status=QualityStatus.UNAVAILABLE.value,
            quality_flags=("NO_DATA",),
        )

    return out


def assess_data_quality(
    measurements: Dict[str, Measurement],
    required_components: Sequence[str],
    *,
    donki_status: str = "UNAVAILABLE",
    donki_endpoints: Optional[Dict[str, str]] = None,
    despike_edits_count: int = 0,
    feeds: Optional[Dict[str, FeedHealth]] = None,
) -> DataQualityReport:
    """Summarize data quality across required and optional products."""
    comp_to_meas = {
        "xray": ("xray_flux",),
        "protons": ("proton_flux_10mev",),
        "solar_wind": ("solar_wind_speed", "imf_bz"),
        "kp": ("kp",),
        "dst": ("dst",),
    }
    missing: List[str] = []
    stale: List[str] = []
    invalid: List[str] = []
    warnings: List[str] = []

    for comp in required_components:
        m_keys = comp_to_meas.get(comp, (comp,))
        statuses = [measurements[k].quality_status for k in m_keys if k in measurements]
        if not statuses or any(st == QualityStatus.UNAVAILABLE.value for st in statuses):
            missing.append(comp)
        elif any(st == QualityStatus.INVALID.value for st in statuses):
            invalid.append(comp)
        elif any(st == QualityStatus.STALE.value for st in statuses):
            stale.append(comp)

    required_ready = not (missing or stale or invalid)
    if missing:
        warnings.append(f"Missing required feeds: {', '.join(missing)}")
    if invalid:
        warnings.append(f"Invalid required feeds: {', '.join(invalid)}")
    if stale:
        warnings.append(f"Stale required feeds: {', '.join(stale)}")
    if donki_status != "AVAILABLE":
        warnings.append(f"NASA DONKI status: {donki_status}")

    if not required_ready:
        overall = "UNAVAILABLE" if len(missing) + len(invalid) >= len(required_components) else "DEGRADED"
    elif donki_status != "AVAILABLE":
        overall = "DEGRADED"
    else:
        overall = "VALID"

    return DataQualityReport(
        overall_status=overall,
        required_ready=required_ready,
        missing_required=tuple(missing),
        stale_required=tuple(stale),
        invalid_required=tuple(invalid),
        donki_status=donki_status,
        donki_endpoints=dict(donki_endpoints or {}),
        feeds=dict(feeds or {}),
        despike_edits_count=despike_edits_count,
        warnings=warnings,
    )
