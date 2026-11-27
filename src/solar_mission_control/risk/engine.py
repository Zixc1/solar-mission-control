"""Outage-safe space weather risk assessment engine."""

from __future__ import annotations

from typing import Any, Dict, Optional, Sequence

from solar_mission_control.config.models import RiskConfig
from solar_mission_control.domain.assessments import ComponentAssessment, RiskAssessment
from solar_mission_control.domain.enums import AssessmentStatus
from solar_mission_control.domain.forecasts import ExternalForecastPoint, ForecastOutlook
from solar_mission_control.domain.telemetry import Measurement
from solar_mission_control.risk.availability_policy import evaluate_component_availability
from solar_mission_control.risk.blending import blend_observation_and_forecast, score_to_risk_level
from solar_mission_control.risk.component_scores import (
    score_geomagnetic,
    score_protons,
    score_solar_wind,
    score_xray,
)
from solar_mission_control.risk.explanations import build_risk_explanations
from solar_mission_control.risk.forecast_component import calculate_forecast_component


class RiskEngine:
    """Computes operational risk strictly respecting availability, freshness, and source policy."""

    def __init__(self, config: RiskConfig) -> None:
        self.config = config

    def assess(
        self,
        measurements: Dict[str, Measurement],
        *,
        kp_forecasts: Sequence[ExternalForecastPoint] = (),
        probabilities: Sequence[Dict[str, Any]] = (),
        l1_source_policy: Optional[Dict[str, Optional[str]]] = None,
    ) -> tuple[RiskAssessment, ForecastOutlook]:
        status, missing_req, comp_statuses = evaluate_component_availability(
            measurements,
            self.config.required_components,
            self.config.context_only_components,
        )

        xr_score, xr_reason = score_xray(measurements.get("xray_flux"))
        pr_score, pr_reason = score_protons(measurements.get("proton_flux_10mev"))
        kp_score, kp_reason = score_geomagnetic(measurements.get("kp"))
        sw_score, sw_reason = score_solar_wind(
            measurements.get("solar_wind_speed"),
            measurements.get("imf_bz"),
        )
        dst_m = measurements.get("dst")

        assessments: Dict[str, ComponentAssessment] = {
            "xray": ComponentAssessment(
                name="xray",
                required="xray" in self.config.required_components,
                status=comp_statuses.get("xray", "UNAVAILABLE"),
                score=xr_score,
                reason=xr_reason,
                age_seconds=measurements["xray_flux"].age_seconds if "xray_flux" in measurements else None,
                maximum_age_seconds=float(self.config.max_xray_age_seconds),
                source=measurements["xray_flux"].source if "xray_flux" in measurements else None,
            ),
            "protons": ComponentAssessment(
                name="protons",
                required="protons" in self.config.required_components,
                status=comp_statuses.get("protons", "UNAVAILABLE"),
                score=pr_score,
                reason=pr_reason,
                age_seconds=measurements["proton_flux_10mev"].age_seconds if "proton_flux_10mev" in measurements else None,
                maximum_age_seconds=float(self.config.max_proton_age_seconds),
                source=measurements["proton_flux_10mev"].source if "proton_flux_10mev" in measurements else None,
            ),
            "kp": ComponentAssessment(
                name="kp",
                required="kp" in self.config.required_components,
                status=comp_statuses.get("kp", "UNAVAILABLE"),
                score=kp_score,
                reason=kp_reason,
                age_seconds=measurements["kp"].age_seconds if "kp" in measurements else None,
                maximum_age_seconds=float(self.config.max_kp_age_seconds),
                source=measurements["kp"].source if "kp" in measurements else None,
            ),
            "solar_wind": ComponentAssessment(
                name="solar_wind",
                required="solar_wind" in self.config.required_components,
                status=comp_statuses.get("solar_wind", "UNAVAILABLE"),
                score=sw_score,
                reason=sw_reason,
                age_seconds=measurements["solar_wind_speed"].age_seconds if "solar_wind_speed" in measurements else None,
                maximum_age_seconds=float(self.config.max_solar_wind_age_seconds),
                source=measurements["solar_wind_speed"].source if "solar_wind_speed" in measurements else None,
            ),
            "dst": ComponentAssessment(
                name="dst",
                required=False,
                status=comp_statuses.get("dst", "UNAVAILABLE"),
                score=None,  # Context-only: never enters observation risk weight
                reason="Context-only ring current index (excluded from observation score)",
                age_seconds=dst_m.age_seconds if dst_m else None,
                maximum_age_seconds=float(self.config.max_dst_age_seconds),
                source=dst_m.source if dst_m else None,
            ),
        }

        comp_score_avail = {
            "xray_risk": xr_score is not None,
            "proton_risk": pr_score is not None,
            "geomagnetic_risk": kp_score is not None,
            "solar_wind_risk": sw_score is not None,
        }

        fc_score, outlook = calculate_forecast_component(kp_forecasts, probabilities)

        if status == AssessmentStatus.AVAILABLE and all(comp_score_avail.values()):
            obs_score: Optional[float] = round(
                self.config.xray_weight * float(xr_score)  # type: ignore[arg-type]
                + self.config.proton_weight * float(pr_score)  # type: ignore[arg-type]
                + self.config.geomagnetic_weight * float(kp_score)  # type: ignore[arg-type]
                + self.config.solar_wind_weight * float(sw_score),  # type: ignore[arg-type]
                1,
            )
            overall = blend_observation_and_forecast(obs_score, fc_score, self.config.forecast_blend_weight)
            available = True
            scored_map = {"X-Ray": xr_score, "Protons": pr_score, "Geomagnetic": kp_score, "Solar Wind": sw_score}
            dominant = max(scored_map.items(), key=lambda kv: float(kv[1] or -1.0))[0]
        else:
            obs_score = None
            overall = None
            available = False
            scored_present = {k: v for k, v in (("X-Ray", xr_score), ("Protons", pr_score), ("Geomagnetic", kp_score), ("Solar Wind", sw_score)) if v is not None}
            dominant = max(scored_present.items(), key=lambda kv: float(kv[1]))[0] if scored_present else None

        concerns, explanations = build_risk_explanations(assessments, missing_req, outlook)
        result = RiskAssessment(
            assessment_status=status.value,
            available=available,
            score=overall,
            observations_only_score=obs_score,
            forecast_component_score=fc_score,
            forecast_available=outlook.available,
            level=score_to_risk_level(overall),
            dominant_factor=dominant,
            missing_components=missing_req,
            component_assessments=assessments,
            component_score_available=comp_score_avail,
            l1_source_policy=dict(l1_source_policy or {}),
            concerns=concerns,
            explanations=explanations,
        )
        return result, outlook
