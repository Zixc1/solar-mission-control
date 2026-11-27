"""Assessment cycle evaluating quality, L1 policy, risk, science diagnostics, and timeline."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List, Optional

from solar_mission_control.config.models import AppConfig
from solar_mission_control.core.clock import ensure_utc, utcnow
from solar_mission_control.domain.assessments import RiskAssessment
from solar_mission_control.domain.forecasts import ForecastOutlook
from solar_mission_control.domain.provenance import DespikeEdit
from solar_mission_control.domain.quality import DataQualityReport, FeedHealth
from solar_mission_control.domain.telemetry import Measurement
from solar_mission_control.observability.metrics import MetricsRegistry
from solar_mission_control.orchestration.acquisition_cycle import AcquiredTelemetry
from solar_mission_control.processing.despiking import despike_solar_wind
from solar_mission_control.processing.l1_consensus import L1ConsensusDiagnostics, compute_l1_consensus
from solar_mission_control.processing.l1_selection import L1SourceSelection, select_nowcast_l1_source, select_observation_series
from solar_mission_control.processing.l1_validation import L1FleetValidation, validate_l1_fleet
from solar_mission_control.processing.quality_assessment import assess_data_quality, build_measurements
from solar_mission_control.risk.engine import RiskEngine
from solar_mission_control.risk.timeline import build_risk_timeline
from solar_mission_control.science.auroral_screening import estimate_auroral_boundary
from solar_mission_control.science.coupling import dynamic_pressure_npa
from solar_mission_control.science.historical_analogs import find_nearest_storm_analog
from solar_mission_control.science.magnetopause import shue_magnetopause_standoff
from solar_mission_control.science.shock_analysis import detect_interplanetary_shock
from solar_mission_control.storage.database import Database
from solar_mission_control.storage.observation_versions import ObservationVersionRepository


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
        obs_sw, obs_sel = select_observation_series(cleaned_sw, l1_val, policy=self.config.l1_policy.observation_policy)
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
                quality_status="VALID" if r.ok else "UNAVAILABLE",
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
                "nowcast_policy": self.config.l1_policy.nowcast_policy,
                "nowcast_source": nowcast_sel.selected_source,
                "nowcast_selection_reason": nowcast_sel.selection_reason,
            },
        )

        sp = measurements["solar_wind_speed"].value
        dn = measurements["solar_wind_density"].value
        bz = measurements["imf_bz"].value
        kp_val = measurements["kp"].value
        dst_val = measurements["dst"].value
        pdyn = dynamic_pressure_npa(sp, dn)

        diagnostics = {
            "magnetopause": shue_magnetopause_standoff(pdyn, bz).to_dict(),
            "shock": detect_interplanetary_shock(obs_sw).to_dict(),
            "auroral": estimate_auroral_boundary(kp_val).to_dict(),
            "storm_analog": find_nearest_storm_analog(kp_val, dst_val, sp),
        }
        timeline = build_risk_timeline(
            acquired.xray,
            acquired.protons,
            obs_sw,
            acquired.kp,
            self.config.risk,
        )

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
