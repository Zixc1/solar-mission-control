"""Explicit L1 source selection policies for observation risk vs operational nowcasting."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime
from typing import Dict, List, Optional, Sequence, Tuple

from solar_mission_control.core.clock import ensure_utc
from solar_mission_control.core.constants import L1_SOURCE_PRIORITY
from solar_mission_control.domain.telemetry import SolarWindData
from solar_mission_control.processing.finite_numbers import MISSING, is_finite_number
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


def _priority_rank(src: str) -> int:
    try:
        return L1_SOURCE_PRIORITY.index(src)
    except ValueError:
        return len(L1_SOURCE_PRIORITY)


def _channel_fresh_age(
    rows: Sequence[SolarWindData],
    attr: str,
    ref_time: datetime,
    max_age_s: float,
) -> Optional[float]:
    """Return minimum age (seconds) of a finite channel value if within max_age_s, else None."""
    ages = [
        max(0.0, (ref_time - ensure_utc(r.timestamp)).total_seconds())
        for r in rows
        if is_finite_number(getattr(r, attr))
    ]
    if not ages:
        return None
    min_age = min(ages)
    return min_age if min_age <= max_age_s else None


def select_observation_series(
    samples: Sequence[SolarWindData],
    validation: Optional[L1FleetValidation] = None,
    policy: str = "swpc_active",
    *,
    max_staleness_seconds: float = 3600.0,
    reference_time: Optional[datetime] = None,
) -> tuple[List[SolarWindData], L1SourceSelection]:
    """Select the L1 solar wind stream for live observation assessment with automatic channel failover."""
    if not samples:
        return [], L1SourceSelection(None, "empty_solar_wind_series", policy)

    ref_time = ensure_utc(reference_time) if reference_time is not None else max(ensure_utc(s.timestamp) for s in samples)
    by_source: Dict[str, List[SolarWindData]] = {}
    for row in samples:
        by_source.setdefault(row.source, []).append(row)

    def _best_complete_source(exclude: Optional[str] = None) -> Optional[str]:
        if (
            validation is not None
            and validation.recommended_source
            and validation.recommended_source != exclude
            and validation.recommended_source in by_source
        ):
            rec_rows = by_source[validation.recommended_source]
            if (
                _channel_fresh_age(rec_rows, "speed", ref_time, max_staleness_seconds) is not None
                and _channel_fresh_age(rec_rows, "bz", ref_time, max_staleness_seconds) is not None
            ):
                return validation.recommended_source
        candidates: List[Tuple[int, int, float, int, str]] = []
        for src_name, rows in by_source.items():
            if src_name == exclude:
                continue
            sp_age = _channel_fresh_age(rows, "speed", ref_time, max_staleness_seconds)
            bz_age = _channel_fresh_age(rows, "bz", ref_time, max_staleness_seconds)
            if sp_age is not None and bz_age is not None:
                worst_age = max(sp_age, bz_age)
                candidates.append((0 if worst_age <= 600.0 else 1, _priority_rank(src_name), worst_age, -len(rows), src_name))
        if not candidates:
            return None
        candidates.sort()
        return candidates[0][4]

    def _best_channel_source(attr: str, exclude: Optional[str] = None) -> Optional[str]:
        candidates: List[Tuple[int, int, float, int, str]] = []
        for src_name, rows in by_source.items():
            if src_name == exclude:
                continue
            ch_age = _channel_fresh_age(rows, attr, ref_time, max_staleness_seconds)
            if ch_age is not None:
                candidates.append((0 if ch_age <= 600.0 else 1, _priority_rank(src_name), ch_age, -len(rows), src_name))
        if not candidates:
            return None
        candidates.sort()
        return candidates[0][4]

    if policy == "fleet_recommended" and validation and validation.recommended_source:
        chosen = by_source.get(validation.recommended_source, [])
        if chosen:
            sp_age = _channel_fresh_age(chosen, "speed", ref_time, max_staleness_seconds)
            bz_age = _channel_fresh_age(chosen, "bz", ref_time, max_staleness_seconds)
            if sp_age is None or bz_age is None:
                alt = _best_complete_source(exclude=validation.recommended_source)
                if alt is not None:
                    return by_source[alt], L1SourceSelection(alt, f"fleet_recommended_incomplete_failover:{alt}", policy)
            return chosen, L1SourceSelection(validation.recommended_source, "fleet_recommended", policy)

    active = [s for s in samples if s.active]
    if active:
        src = active[-1].source
        sp_age = _channel_fresh_age(active, "speed", ref_time, max_staleness_seconds)
        bz_age = _channel_fresh_age(active, "bz", ref_time, max_staleness_seconds)
        if sp_age is not None and bz_age is not None:
            return active, L1SourceSelection(src, "swpc_active_stream", policy)

        # Tier 1: fail over to a single complete healthy L1 spacecraft (e.g. IMAP / DSCOVR / ACE)
        alt = _best_complete_source(exclude=src)
        if alt is not None:
            missing_ch = (
                "mag"
                if (sp_age is not None and bz_age is None)
                else ("plasma" if (bz_age is not None and sp_age is None) else "plasma_and_mag")
            )
            return by_source[alt], L1SourceSelection(alt, f"swpc_active_missing_{missing_ch}_failover:{alt}", policy)

        # Tier 2: split-instrument fallback if no single spacecraft has both fresh plasma and mag
        if sp_age is not None and bz_age is None:
            mag_src = _best_channel_source("bz", exclude=src)
            if mag_src is not None:
                mag_rows = [
                    replace(r, speed=MISSING, density=MISSING, temperature=MISSING)
                    for r in by_source[mag_src]
                    if is_finite_number(r.bz) or is_finite_number(r.bt)
                ]
                combined = sorted(active + mag_rows, key=lambda r: (r.timestamp, r.source))
                return combined, L1SourceSelection(f"{src}+{mag_src}", f"swpc_active_split_mag_failover:{mag_src}", policy)
        elif bz_age is not None and sp_age is None:
            plasma_src = _best_channel_source("speed", exclude=src)
            if plasma_src is not None:
                plasma_rows = [
                    replace(r, bx=MISSING, by=MISSING, bz=MISSING, bt=MISSING)
                    for r in by_source[plasma_src]
                    if is_finite_number(r.speed) or is_finite_number(r.density)
                ]
                combined = sorted(active + plasma_rows, key=lambda r: (r.timestamp, r.source))
                return combined, L1SourceSelection(f"{src}+{plasma_src}", f"swpc_active_split_plasma_failover:{plasma_src}", policy)

        # Tier 3: no healthy backup available -> return active stream so build_measurements fails closed
        return active, L1SourceSelection(src, "swpc_active_stream", policy)

    # Fall back to freshest complete source if no active flag is present
    alt = _best_complete_source()
    if alt is not None:
        return by_source[alt], L1SourceSelection(alt, "freshest_complete_no_active_flag", policy)

    latest = max(samples, key=lambda s: s.timestamp)
    chosen = [s for s in samples if s.source == latest.source]
    return chosen, L1SourceSelection(latest.source, "freshest_available_no_active_flag", policy)
