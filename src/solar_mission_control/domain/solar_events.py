"""Solar and heliospheric event records (NASA DONKI and NOAA SWPC)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class SolarFlare:
    flare_id: str
    begin_time: Optional[datetime]
    peak_time: Optional[datetime]
    end_time: Optional[datetime]
    class_type: str
    source_location: str = ""
    active_region: Optional[int] = None
    note: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "flare_id": self.flare_id,
            "begin_time": self.begin_time.isoformat() if self.begin_time else None,
            "peak_time": self.peak_time.isoformat() if self.peak_time else None,
            "end_time": self.end_time.isoformat() if self.end_time else None,
            "class_type": self.class_type,
            "source_location": self.source_location,
            "active_region": self.active_region,
            "note": self.note,
        }


@dataclass(frozen=True)
class CME:
    activity_id: str
    start_time: Optional[datetime]
    speed_kms: Optional[float]
    half_angle_deg: Optional[float] = None
    latitude_deg: Optional[float] = None
    longitude_deg: Optional[float] = None
    cme_type: str = ""
    is_earth_directed: bool = False
    is_most_accurate: bool = False
    note: str = ""
    estimated_arrival: Optional[datetime] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "activity_id": self.activity_id,
            "start_time": self.start_time.isoformat() if self.start_time else None,
            "speed_kms": self.speed_kms,
            "half_angle_deg": self.half_angle_deg,
            "latitude_deg": self.latitude_deg,
            "longitude_deg": self.longitude_deg,
            "cme_type": self.cme_type,
            "is_earth_directed": self.is_earth_directed,
            "is_most_accurate": self.is_most_accurate,
            "note": self.note,
            "estimated_arrival": self.estimated_arrival.isoformat() if self.estimated_arrival else None,
        }


@dataclass(frozen=True)
class CMEArrivalDistribution:
    activity_id: str
    median_transit_hours: float
    p10_transit_hours: float
    p90_transit_hours: float
    median_arrival_utc: str
    p10_arrival_utc: str
    p90_arrival_utc: str
    speed_kms: float
    ambient_wind_kms: float
    drag_gamma_km_inv: float
    method: str = "drag_based_monte_carlo"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class GeomagneticStorm:
    gst_id: str
    start_time: Optional[datetime]
    max_kp: Optional[float] = None
    kp_readings: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "gst_id": self.gst_id,
            "start_time": self.start_time.isoformat() if self.start_time else None,
            "max_kp": self.max_kp,
            "kp_readings": list(self.kp_readings),
        }


@dataclass(frozen=True)
class InterplanetaryShock:
    activity_id: str
    event_time: Optional[datetime]
    location: str = "Earth"
    instruments: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "activity_id": self.activity_id,
            "event_time": self.event_time.isoformat() if self.event_time else None,
            "location": self.location,
            "instruments": list(self.instruments),
        }


@dataclass(frozen=True)
class SolarEnergeticParticle:
    sep_id: str
    event_time: Optional[datetime]
    instruments: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "sep_id": self.sep_id,
            "event_time": self.event_time.isoformat() if self.event_time else None,
            "instruments": list(self.instruments),
        }


@dataclass(frozen=True)
class HighSpeedStream:
    hss_id: str
    event_time: Optional[datetime]
    instruments: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "hss_id": self.hss_id,
            "event_time": self.event_time.isoformat() if self.event_time else None,
            "instruments": list(self.instruments),
        }


@dataclass(frozen=True)
class WSAEnlilSimulation:
    simulation_id: str
    model_completion_time: Optional[datetime]
    estimated_shock_arrival_time: Optional[datetime] = None
    estimated_duration_hours: Optional[float] = None
    kp_18: Optional[float] = None
    kp_90: Optional[float] = None
    kp_135: Optional[float] = None
    kp_180: Optional[float] = None
    is_earth_gb: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "simulation_id": self.simulation_id,
            "model_completion_time": self.model_completion_time.isoformat() if self.model_completion_time else None,
            "estimated_shock_arrival_time": (
                self.estimated_shock_arrival_time.isoformat() if self.estimated_shock_arrival_time else None
            ),
            "estimated_duration_hours": self.estimated_duration_hours,
            "kp_18": self.kp_18,
            "kp_90": self.kp_90,
            "kp_135": self.kp_135,
            "kp_180": self.kp_180,
            "is_earth_gb": self.is_earth_gb,
        }


@dataclass(frozen=True)
class DonkiNotification:
    message_id: str
    message_type: str
    issue_time: Optional[datetime]
    body: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "message_id": self.message_id,
            "message_type": self.message_type,
            "issue_time": self.issue_time.isoformat() if self.issue_time else None,
            "body": self.body,
        }


@dataclass(frozen=True)
class MagnetopauseCrossing:
    mpc_id: str
    event_time: Optional[datetime]
    instruments: List[str] = field(default_factory=list)
    linked_event_ids: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "mpc_id": self.mpc_id,
            "event_time": self.event_time.isoformat() if self.event_time else None,
            "instruments": list(self.instruments),
            "linked_event_ids": list(self.linked_event_ids),
        }


@dataclass(frozen=True)
class RadiationBeltEnhancement:
    rbe_id: str
    event_time: Optional[datetime]
    instruments: List[str] = field(default_factory=list)
    linked_event_ids: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "rbe_id": self.rbe_id,
            "event_time": self.event_time.isoformat() if self.event_time else None,
            "instruments": list(self.instruments),
            "linked_event_ids": list(self.linked_event_ids),
        }
