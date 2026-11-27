"""Policy-driven input selection from a read-only telemetry archive snapshot."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Dict, List

from solar_mission_control.domain.enums import ReplayPolicy
from solar_mission_control.domain.telemetry import (
    DstObservation,
    KpObservation,
    ProtonData,
    SolarWindData,
    XRayData,
)
from solar_mission_control.storage.database import Database
from solar_mission_control.storage.observation_versions import ObservationVersionRepository
from solar_mission_control.storage.telemetry_repository import TelemetryRepository


@dataclass
class SelectedReplayInputs:
    xray: List[XRayData] = field(default_factory=list)
    protons: List[ProtonData] = field(default_factory=list)
    solar_wind: List[SolarWindData] = field(default_factory=list)
    kp: List[KpObservation] = field(default_factory=list)
    dst: List[DstObservation] = field(default_factory=list)
    input_provenance: Dict[str, str] = field(default_factory=dict)
    limitations: List[str] = field(default_factory=list)


def select_replay_inputs(
    db: Database,
    *,
    at: datetime,
    hours_back: int = 48,
    policy: ReplayPolicy = ReplayPolicy.AS_KNOWN_THEN,
    allow_legacy: bool = False,
) -> SelectedReplayInputs:
    """Load archived inputs at ``at`` strictly honoring ``policy`` and ``allow_legacy``."""
    cutoff = at - timedelta(hours=max(1, int(hours_back)))
    tel = TelemetryRepository(db)
    ver = ObservationVersionRepository(db)

    xray = tel.get_xray_range(cutoff, at)
    protons = tel.get_protons_range(cutoff, at)
    solar_wind = tel.get_solar_wind_range(cutoff, at)

    if policy == ReplayPolicy.AS_KNOWN_THEN:
        kp = ver.get_kp_as_known_at(cutoff, at, as_of=at, allow_legacy=allow_legacy)
        dst = ver.get_dst_as_known_at(cutoff, at, as_of=at, allow_legacy=allow_legacy)
        kp_mode = "versioned_as_known_then"
        dst_mode = "versioned_as_known_then"
    else:
        kp = ver.get_latest_revised_kp(cutoff, at)
        dst = ver.get_latest_revised_dst(cutoff, at)
        kp_mode = "final_revised_truth_retrospective"
        dst_mode = "final_revised_truth_retrospective"

    limitations = [
        "GOES X-ray, GOES proton, and RTSW rows are windowed by observation timestamp.",
        "External NOAA Kp forecast and flare probability feeds are not replayed unless archived separately.",
    ]
    if policy == ReplayPolicy.FINAL_REVISED_TRUTH:
        limitations.insert(
            0,
            "RETROSPECTIVE ANALYSIS: Later upstream revisions of Kp and Dst were included.",
        )

    return SelectedReplayInputs(
        xray=xray,
        protons=protons,
        solar_wind=solar_wind,
        kp=kp,
        dst=dst,
        input_provenance={
            "kp": kp_mode,
            "dst": dst_mode,
            "xray": "timestamp_windowed",
            "protons": "timestamp_windowed",
            "solar_wind": "timestamp_windowed",
            "allow_legacy": str(bool(allow_legacy)).lower(),
        },
        limitations=limitations,
    )
