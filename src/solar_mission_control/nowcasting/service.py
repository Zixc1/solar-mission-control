"""Nowcasting service enforcing archive-before-publication workflow."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple

from solar_mission_control.config.models import AppConfig
from solar_mission_control.domain.forecasts import ForecastIssuance
from solar_mission_control.domain.telemetry import DstObservation, KpObservation, SolarWindData
from solar_mission_control.nowcasting.issuance import build_forecast_issuance
from solar_mission_control.nowcasting.model_registry import ModelRegistry
from solar_mission_control.processing.l1_consensus import L1ConsensusDiagnostics
from solar_mission_control.processing.l1_selection import L1SourceSelection
from solar_mission_control.storage.forecast_repository import ForecastRepository


class NowcastingService:
    """Issues forecasts using the operational registered model and archives before publication."""

    def __init__(
        self,
        config: AppConfig,
        forecast_repo: Optional[ForecastRepository] = None,
        registry: Optional[ModelRegistry] = None,
    ) -> None:
        self.config = config
        self.forecast_repo = forecast_repo
        self.registry = registry or ModelRegistry()

    def issue(
        self,
        *,
        solar_wind: Sequence[SolarWindData],
        dst: Sequence[DstObservation],
        kp: Sequence[KpObservation],
        l1_selection: L1SourceSelection,
        l1_consensus: Optional[L1ConsensusDiagnostics] = None,
        conformal_half_widths: Optional[Dict[int, float]] = None,
        reference_time: Optional[datetime] = None,
        archive: bool = True,
    ) -> ForecastIssuance:
        model = self.registry.active_operational()
        issuance = build_forecast_issuance(
            config=self.config,
            model_record=model,
            solar_wind=solar_wind,
            dst=dst,
            kp=kp,
            l1_selection=l1_selection,
            l1_consensus=l1_consensus,
            conformal_half_widths=conformal_half_widths,
            reference_time=reference_time,
        )
        if archive and self.forecast_repo is not None and issuance.available:
            self.forecast_repo.save_issuance(issuance)
        return issuance

    def issue_with_shadow(
        self,
        *,
        solar_wind: Sequence[SolarWindData],
        dst: Sequence[DstObservation],
        kp: Sequence[KpObservation],
        l1_selection: L1SourceSelection,
        shadow_evaluator: Optional[Any] = None,
        l1_consensus: Optional[L1ConsensusDiagnostics] = None,
        conformal_half_widths: Optional[Dict[int, float]] = None,
        conformal_by_model: Optional[Dict[str, Dict[int, float]]] = None,
        input_quality: str = "VALID",
        reference_time: Optional[datetime] = None,
        archive: bool = True,
    ) -> Tuple[ForecastIssuance, List[Dict[str, Any]]]:
        """Issue operational forecast unchanged and evaluate shadow candidates prospectively."""
        operational = self.issue(
            solar_wind=solar_wind,
            dst=dst,
            kp=kp,
            l1_selection=l1_selection,
            l1_consensus=l1_consensus,
            conformal_half_widths=conformal_half_widths,
            reference_time=reference_time,
            archive=archive,
        )
        shadow_results: List[Dict[str, Any]] = []
        if shadow_evaluator is not None:
            shadow_results = shadow_evaluator.evaluate_step(
                solar_wind=solar_wind,
                dst=dst,
                kp=kp,
                l1_selection=l1_selection,
                conformal_by_model=conformal_by_model,
                input_quality=input_quality,
                reference_time=reference_time,
            )
        return operational, shadow_results
