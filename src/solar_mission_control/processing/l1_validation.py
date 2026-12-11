"""L1 fleet cross-spacecraft validation (DSCOVR, ACE, SOLAR-1, IMAP)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from statistics import median
from typing import Any, Dict, List, Optional, Sequence

from solar_mission_control.core.clock import ensure_utc, utcnow
from solar_mission_control.core.constants import L1_SOURCE_PRIORITY
from solar_mission_control.domain.telemetry import SolarWindData
from solar_mission_control.processing.finite_numbers import is_finite_number


@dataclass(frozen=True)
class SourceSummary:
    source: str
    sample_count: int
    active: bool
    latest_timestamp: str
    age_seconds: float
    eligible: bool
    median_speed: Optional[float]
    median_bz: Optional[float]
    median_bt: Optional[float]
    has_plasma: bool = False
    has_mag: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class L1FleetValidation:
    fleet_status: str  # SINGLE_SOURCE | NOMINAL_AGREEMENT | DIVERGENCE_DETECTED | UNAVAILABLE
    active_source: Optional[str]
    recommended_source: Optional[str]
    selection_reason: str
    divergence_detected: bool
    speed_spread_kms: Optional[float] = None
    bz_spread_nt: Optional[float] = None
    sources: Dict[str, SourceSummary] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "fleet_status": self.fleet_status,
            "active_source": self.active_source,
            "recommended_source": self.recommended_source,
            "selection_reason": self.selection_reason,
            "divergence_detected": self.divergence_detected,
            "speed_spread_kms": self.speed_spread_kms,
            "bz_spread_nt": self.bz_spread_nt,
            "sources": {k: v.to_dict() for k, v in self.sources.items()},
        }


def validate_l1_fleet(
    samples: Sequence[SolarWindData],
    *,
    window_minutes: int = 30,
    max_staleness_seconds: float = 3600.0,
    reference_time: Optional[datetime] = None,
    speed_divergence_threshold_kms: float = 120.0,
    bz_divergence_threshold_nt: float = 6.0,
) -> L1FleetValidation:
    """Compare L1 spacecraft over a recent window and detect inter-source divergence."""
    now = ensure_utc(reference_time) if reference_time is not None else utcnow()
    cutoff = now - timedelta(minutes=max(1, int(window_minutes)))
    recent = [s for s in samples if ensure_utc(s.timestamp) >= cutoff and ensure_utc(s.timestamp) <= now]

    if not recent:
        return L1FleetValidation(
            fleet_status="UNAVAILABLE",
            active_source=None,
            recommended_source=None,
            selection_reason="no_recent_l1_samples",
            divergence_detected=False,
        )

    grouped: Dict[str, List[SolarWindData]] = {}
    for s in recent:
        grouped.setdefault(s.source or "UNKNOWN", []).append(s)

    summaries: Dict[str, SourceSummary] = {}
    active_source: Optional[str] = None
    for src, items in sorted(grouped.items()):
        latest = max(items, key=lambda x: x.timestamp)
        age = max(0.0, (now - ensure_utc(latest.timestamp)).total_seconds())
        speeds = [x.speed for x in items if is_finite_number(x.speed)]
        bzs = [x.bz for x in items if is_finite_number(x.bz)]
        bts = [x.bt for x in items if is_finite_number(x.bt)]
        fresh_speeds = [
            x.speed for x in items
            if is_finite_number(x.speed)
            and max(0.0, (now - ensure_utc(x.timestamp)).total_seconds()) <= max_staleness_seconds
        ]
        fresh_bzs = [
            x.bz for x in items
            if is_finite_number(x.bz)
            and max(0.0, (now - ensure_utc(x.timestamp)).total_seconds()) <= max_staleness_seconds
        ]
        has_plasma = bool(fresh_speeds)
        has_mag = bool(fresh_bzs)
        is_act = any(x.active for x in items)
        if is_act:
            active_source = src
        eligible = age <= max_staleness_seconds and (has_plasma or has_mag)
        summaries[src] = SourceSummary(
            source=src,
            sample_count=len(items),
            active=is_act,
            latest_timestamp=ensure_utc(latest.timestamp).isoformat(),
            age_seconds=age,
            eligible=eligible,
            median_speed=float(median(speeds)) if speeds else None,
            median_bz=float(median(bzs)) if bzs else None,
            median_bt=float(median(bts)) if bts else None,
            has_plasma=has_plasma,
            has_mag=has_mag,
        )

    eligible_sources = [s for s in summaries.values() if s.eligible]
    if not eligible_sources:
        return L1FleetValidation(
            fleet_status="UNAVAILABLE",
            active_source=active_source,
            recommended_source=None,
            selection_reason="all_l1_sources_stale_or_invalid",
            divergence_detected=False,
            sources=summaries,
        )

    speeds_med = [s.median_speed for s in eligible_sources if s.median_speed is not None]
    bzs_med = [s.median_bz for s in eligible_sources if s.median_bz is not None]
    speed_spread = (max(speeds_med) - min(speeds_med)) if len(speeds_med) >= 2 else None
    bz_spread = (max(bzs_med) - min(bzs_med)) if len(bzs_med) >= 2 else None
    divergent = bool(
        (speed_spread is not None and speed_spread > speed_divergence_threshold_kms)
        or (bz_spread is not None and bz_spread > bz_divergence_threshold_nt)
    )

    if len(eligible_sources) == 1:
        only = eligible_sources[0]
        return L1FleetValidation(
            fleet_status="SINGLE_SOURCE",
            active_source=active_source,
            recommended_source=only.source,
            selection_reason="single_eligible_source",
            divergence_detected=False,
            sources=summaries,
        )

    def _priority_rank(src_name: str) -> int:
        try:
            return L1_SOURCE_PRIORITY.index(src_name)
        except ValueError:
            return len(L1_SOURCE_PRIORITY)

    complete_sources = [s for s in eligible_sources if s.has_plasma and s.has_mag]

    # Prefer active eligible source when complete and not divergent; else fail over to complete standby
    if active_source and summaries[active_source].eligible and not divergent:
        act_summary = summaries[active_source]
        if (act_summary.has_plasma and act_summary.has_mag) or not complete_sources:
            rec = active_source
            reason = "active_source_in_fleet_agreement"
        else:
            best = sorted(
                complete_sources,
                key=lambda s: (0 if s.age_seconds <= 600.0 else 1, _priority_rank(s.source), s.age_seconds, -s.sample_count, s.source),
            )[0]
            missing_ch = "mag" if not act_summary.has_mag else "plasma"
            rec = best.source
            reason = f"active_source_missing_{missing_ch}_failover"
    else:
        pool = complete_sources if complete_sources else eligible_sources
        best = sorted(pool, key=lambda s: (s.age_seconds, -s.sample_count, s.source))[0]
        rec = best.source
        reason = "freshest_eligible_during_divergence" if divergent else "freshest_eligible"

    return L1FleetValidation(
        fleet_status="DIVERGENCE_DETECTED" if divergent else "NOMINAL_AGREEMENT",
        active_source=active_source,
        recommended_source=rec,
        selection_reason=reason,
        divergence_detected=divergent,
        speed_spread_kms=speed_spread,
        bz_spread_nt=bz_spread,
        sources=summaries,
    )
