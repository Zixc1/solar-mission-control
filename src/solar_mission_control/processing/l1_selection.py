"""Explicit L1 source selection policies for observation risk vs operational nowcasting."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Sequence

from solar_mission_control.domain.telemetry import SolarWindData
from solar_mission_control.processing.l1_validation import L1FleetValidation


@dataclass(frozen=True)
class L1SourceSelection:
    selected_source: Optional[str]
    selection_reason: str
    policy: str


def select_nowcast_l1_source(validation: Optional[L1FleetValidation]) -> L1SourceSelection:
    """Select L1 source for operational nowcasting: recommended -> active -> freshest eligible."""
    if validation is None or not validation.sources:
        return L1SourceSelection(None, "no_l1_validation_available", "fleet_recommended")
    if validation.recommended_source:
        return L1SourceSelection(
            validation.recommended_source,
            f"fleet_recommended:{validation.selection_reason}",
            "fleet_recommended",
        )
    if validation.active_source and validation.active_source in validation.sources:
        if validation.sources[validation.active_source].eligible:
            return L1SourceSelection(validation.active_source, "swpc_active_fallback", "fleet_recommended")
    eligible = [s for s in validation.sources.values() if s.eligible]
    if eligible:
        freshest = min(eligible, key=lambda s: (s.age_seconds, s.source))
        return L1SourceSelection(freshest.source, "freshest_eligible_fallback", "fleet_recommended")
    return L1SourceSelection(None, "no_eligible_l1_source", "fleet_recommended")


def select_observation_series(
    samples: Sequence[SolarWindData],
    validation: Optional[L1FleetValidation] = None,
    policy: str = "swpc_active",
) -> tuple[List[SolarWindData], L1SourceSelection]:
    """Select the L1 solar wind stream for live observation assessment."""
    if not samples:
        return [], L1SourceSelection(None, "empty_solar_wind_series", policy)

    if policy == "fleet_recommended" and validation and validation.recommended_source:
        chosen = [s for s in samples if s.source == validation.recommended_source]
        if chosen:
            return chosen, L1SourceSelection(validation.recommended_source, "fleet_recommended", policy)

    active = [s for s in samples if s.active]
    if active:
        src = active[-1].source
        return active, L1SourceSelection(src, "swpc_active_stream", policy)

    # Fall back to freshest source present
    latest = max(samples, key=lambda s: s.timestamp)
    chosen = [s for s in samples if s.source == latest.source]
    return chosen, L1SourceSelection(latest.source, "freshest_available_no_active_flag", policy)
