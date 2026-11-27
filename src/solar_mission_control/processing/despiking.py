"""Hampel and physical-bounds despiking preserving raw-vs-cleaned audit diffs."""

from __future__ import annotations

from dataclasses import replace
from statistics import median
from typing import List, Optional, Sequence, Tuple

from solar_mission_control.core.constants import (
    IMF_BT_BOUNDS_NT,
    IMF_BZ_BOUNDS_NT,
    SOLAR_WIND_DENSITY_BOUNDS_CC,
    SOLAR_WIND_SPEED_BOUNDS_KMS,
)
from solar_mission_control.domain.provenance import DespikeEdit
from solar_mission_control.domain.telemetry import SolarWindData
from solar_mission_control.processing.finite_numbers import MISSING, is_finite_number
from solar_mission_control.processing.timestamps import timestamp_iso


def hampel_clean(
    values: Sequence[float],
    window_half: int = 3,
    n_sigma: float = 3.5,
    bounds: Optional[Tuple[float, float]] = None,
) -> List[float]:
    """Despike numeric sequence handling edge windows, zero-MAD plateaus, and NaNs."""
    n = len(values)
    cleaned: List[float] = list(values)
    for i in range(n):
        val = values[i]
        if not is_finite_number(val):
            cleaned[i] = MISSING
            continue
        if bounds is not None and not (bounds[0] <= val <= bounds[1]):
            lo = max(0, i - window_half)
            hi = min(n, i + window_half + 1)
            neighbors = [
                values[j]
                for j in range(lo, hi)
                if j != i and is_finite_number(values[j]) and bounds[0] <= values[j] <= bounds[1]
            ]
            cleaned[i] = float(median(neighbors)) if neighbors else MISSING
            continue

        lo = max(0, i - window_half)
        hi = min(n, i + window_half + 1)
        window = [values[j] for j in range(lo, hi) if is_finite_number(values[j])]
        if len(window) < 3:
            continue
        med = float(median(window))
        abs_devs = [abs(x - med) for x in window]
        mad = float(median(abs_devs))
        if mad == 0.0:
            # Zero-MAD plateau: detect large isolated jump (>25% or >5 units from constant baseline)
            scale = max(abs(med) * 0.25, 5.0)
            if abs(val - med) > scale:
                cleaned[i] = med
        else:
            sigma = 1.4826 * mad
            if abs(val - med) > n_sigma * sigma:
                cleaned[i] = med
    return cleaned


def despike_solar_wind(
    samples: Sequence[SolarWindData],
    window_half: int = 3,
    n_sigma: float = 3.5,
) -> Tuple[List[SolarWindData], List[DespikeEdit]]:
    """Despike solar wind series per source and return ``(cleaned, audit_edits)``."""
    if not samples:
        return [], []

    by_source: dict[str, List[SolarWindData]] = {}
    for s in samples:
        by_source.setdefault(s.source or "UNKNOWN", []).append(s)

    cleaned_all: List[SolarWindData] = []
    edits: List[DespikeEdit] = []

    for src, grp in by_source.items():
        ordered = sorted(grp, key=lambda x: x.timestamp)
        c_speed = hampel_clean([x.speed for x in ordered], window_half, n_sigma, SOLAR_WIND_SPEED_BOUNDS_KMS)
        c_dens = hampel_clean([x.density for x in ordered], window_half, n_sigma, SOLAR_WIND_DENSITY_BOUNDS_CC)
        c_bz = hampel_clean([x.bz for x in ordered], window_half, n_sigma, IMF_BZ_BOUNDS_NT)
        c_bt = hampel_clean([x.bt for x in ordered], window_half, n_sigma, IMF_BT_BOUNDS_NT)

        for idx, orig in enumerate(ordered):
            repaired = replace(
                orig,
                speed=c_speed[idx],
                density=c_dens[idx],
                bz=c_bz[idx],
                bt=c_bt[idx],
            )
            cleaned_all.append(repaired)
            ts_str = timestamp_iso(orig.timestamp) or ""
            for fname, raw_v, clean_v in (
                ("speed", orig.speed, repaired.speed),
                ("density", orig.density, repaired.density),
                ("bz", orig.bz, repaired.bz),
                ("bt", orig.bt, repaired.bt),
            ):
                raw_ok = is_finite_number(raw_v)
                clean_ok = is_finite_number(clean_v)
                if raw_ok != clean_ok or (raw_ok and clean_ok and abs(raw_v - clean_v) > 1e-9):
                    edits.append(
                        DespikeEdit(
                            source=src,
                            observation_time=ts_str,
                            field_name=fname,
                            raw_value=float(raw_v) if raw_ok else None,
                            cleaned_value=float(clean_v) if clean_ok else None,
                        )
                    )

    cleaned_all.sort(key=lambda x: (x.timestamp, x.source))
    return cleaned_all, edits
