"""Hourly and sub-hour time-series alignment with explicit feature_available_at tracking."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from statistics import median
from typing import Dict, List, Optional, Sequence

from solar_mission_control.core.clock import ensure_utc
from solar_mission_control.domain.telemetry import SolarWindData
from solar_mission_control.processing.finite_numbers import is_finite_number


def floor_to_hour(dt: datetime) -> datetime:
    u = ensure_utc(dt)
    return u.replace(minute=0, second=0, microsecond=0, tzinfo=timezone.utc)


def align_solar_wind_hourly(samples: Sequence[SolarWindData]) -> Dict[datetime, Dict[str, Optional[float]]]:
    """Aggregate solar wind samples onto UTC hour bins using finite medians."""
    buckets: Dict[datetime, List[SolarWindData]] = defaultdict(list)
    for s in samples:
        buckets[floor_to_hour(s.timestamp)].append(s)

    aligned: Dict[datetime, Dict[str, Optional[float]]] = {}
    for hr, items in sorted(buckets.items()):
        speeds = [s.speed for s in items if is_finite_number(s.speed)]
        dens = [s.density for s in items if is_finite_number(s.density)]
        bzs = [s.bz for s in items if is_finite_number(s.bz)]
        bys = [s.by for s in items if is_finite_number(s.by)]
        bts = [s.bt for s in items if is_finite_number(s.bt)]
        latest_obs = max(ensure_utc(s.timestamp) for s in items)
        aligned[hr] = {
            "speed": median(speeds) if speeds else None,
            "density": median(dens) if dens else None,
            "bz": median(bzs) if bzs else None,
            "by": median(bys) if bys else None,
            "bt": median(bts) if bts else None,
            "count": float(len(items)),
            "feature_available_at_epoch": latest_obs.timestamp(),
        }
    return aligned
