"""Finite-number and strict boolean parsing primitives (never coerce missing to 0)."""

from __future__ import annotations

import math
from typing import Any, Optional

MISSING = float("nan")


def is_finite_number(value: Any) -> bool:
    """Return True iff ``value`` is a real, non-boolean finite number."""
    if value is None or isinstance(value, bool):
        return False
    try:
        num = float(value)
    except (TypeError, ValueError):
        return False
    return math.isfinite(num)


def as_float(value: Any, default: float = MISSING) -> float:
    """Parse a finite float, returning ``default`` (NaN by default) if missing or non-finite."""
    if not is_finite_number(value):
        return default
    return float(value)


def as_optional_float(value: Any) -> Optional[float]:
    """Parse a finite float or return None if missing/non-finite."""
    if not is_finite_number(value):
        return None
    return float(value)


def as_int(value: Any, default: Optional[int] = None) -> Optional[int]:
    """Parse a finite integer or return ``default``."""
    if not is_finite_number(value):
        return default
    return int(round(float(value)))


def as_bool(value: Any, default: bool = False) -> bool:
    """Strictly parse JSON/string booleans (``'false'`` -> False, not truthy string)."""
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    if isinstance(value, (int, float)):
        if not math.isfinite(float(value)):
            return default
        return bool(int(value))
    if isinstance(value, str):
        text = value.strip().lower()
        if text in {"true", "1", "yes", "y", "on"}:
            return True
        if text in {"false", "0", "no", "n", "off", ""}:
            return False
    return default
