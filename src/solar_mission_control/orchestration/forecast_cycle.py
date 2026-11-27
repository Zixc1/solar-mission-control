"""Forecast issuance cycle strictly persisting forecasts BEFORE publication."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from solar_mission_control.domain.forecasts import ForecastIssuance
from solar_mission_control.nowcasting.service import NowcastingService
from solar_mission_control.observability.metrics import MetricsRegistry
from solar_mission_control.orchestration.acquisition_cycle import AcquiredTelemetry
from solar_mission_control.orchestration.assessment_cycle import AssessmentOutput


class ForecastCycle:
    """Issues and archives nowcasts during background assessment (never on GET reads)."""

    def __init__(self, nowcasting: NowcastingService, metrics: Optional[MetricsRegistry] = None) -> None:
        self.nowcasting = nowcasting
        self.metrics = metrics

    def run(
        self,
        acquired: AcquiredTelemetry,
        assessed: AssessmentOutput,
        *,
        reference_time: Optional[datetime] = None,
    ) -> ForecastIssuance:
        try:
            return self.nowcasting.issue(
                solar_wind=assessed.cleaned_solar_wind,
                dst=acquired.dst,
                kp=acquired.kp,
                l1_selection=assessed.nowcast_l1_selection,
                l1_consensus=assessed.l1_consensus,
                reference_time=reference_time,
                archive=True,
            )
        except Exception:
            if self.metrics is not None:
                self.metrics.inc("forecast_issuance_failures_total")
            raise
