"""Finite-only telemetry trend calculation (rising, steady, falling, unavailable)."""

from __future__ import annotations

from typing import Optional, Sequence

from solar_mission_control.processing.finite_numbers import is_finite_number


def compute_trend(values: Sequence[Optional[float]], tolerance: float = 0.05) -> str:
    """Compute directional trend over finite values only; return 'UNAVAILABLE' if < 2 points."""
    finite = [float(v) for v in values if is_finite_number(v)]
    if len(finite) < 2:
        return "UNAVAILABLE"
    mid = len(finite) // 2
    early = sum(finite[:mid]) / max(1, mid)
    late = sum(finite[mid:]) / max(1, len(finite) - mid)
    denom = max(abs(early), 1e-9)
    rel = (late - early) / denom
    if rel > tolerance:
        return "RISING"
    if rel < -tolerance:
        return "FALLING"
    return "STEADY"
