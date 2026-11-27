"""Null-safe and NaN-safe display formatting across text, HTML, PDF, and alert outputs."""

from __future__ import annotations

from typing import Any, Optional

from solar_mission_control.processing.finite_numbers import is_finite_number


def format_number(
    value: Any,
    spec: str = ".1f",
    missing: str = "N/A",
    suffix: str = "",
) -> str:
    """Format a finite numeric value or return ``missing`` ('N/A' by default)."""
    if not is_finite_number(value):
        return missing
    return f"{float(value):{spec}}{suffix}"


def format_percent(value: Any, spec: str = ".0f", missing: str = "N/A") -> str:
    """Format a percentage (0-100) safely without coercing missing values to 0%."""
    if not is_finite_number(value):
        return missing
    return f"{float(value):{spec}}%"


def format_scientific(value: Any, digits: int = 2, missing: str = "N/A") -> str:
    """Format scientific notation (e.g., GOES X-ray flux) safely."""
    if not is_finite_number(value):
        return missing
    return f"{float(value):.{digits}e}"


def format_age(age_seconds: Optional[float], missing: str = "N/A") -> str:
    """Format measurement age in human-readable seconds/minutes/hours."""
    if not is_finite_number(age_seconds):
        return missing
    sec = max(0.0, float(age_seconds))
    if sec < 90:
        return f"{sec:.0f}s"
    if sec < 5400:
        return f"{sec / 60.0:.1f}m"
    return f"{sec / 3600.0:.1f}h"


def blank_if_zero(value: Any, spec: str = ".1f") -> str:
    """Format finite non-zero numeric values; return blank string if missing or zero."""
    if not is_finite_number(value) or float(value) == 0.0:
        return ""
    return f"{float(value):{spec}}"
