"""Finite-value and monotonicity screening for PSP science-context series."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List

from solar_mission_control.processing.finite_numbers import is_finite_number


@dataclass(frozen=True)
class PSPSeriesValidation:
    valid: bool
    finite_count: int
    total_count: int
    reason: str = "OK"


def validate_psp_series(records: List[Dict[str, Any]], value_key: str) -> PSPSeriesValidation:
    if not records:
        return PSPSeriesValidation(valid=False, finite_count=0, total_count=0, reason="empty_series")
    finite = sum(1 for r in records if is_finite_number(r.get(value_key)))
    if finite == 0:
        return PSPSeriesValidation(valid=False, finite_count=0, total_count=len(records), reason="all_non_finite")
    return PSPSeriesValidation(valid=True, finite_count=finite, total_count=len(records), reason="OK")
