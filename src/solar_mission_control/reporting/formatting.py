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


def format_hours_days(abs_hours: float) -> str:
    """Format a non-negative duration in hours, including days when >= 24 hours."""
    h = max(0.0, float(abs_hours))
    if h < 1.0:
        return "<1 h"
    if h < 24.0:
        return f"{int(round(h))} h"
    total_h = int(round(h))
    days, rem_h = divmod(total_h, 24)
    if rem_h:
        return f"{days}d {rem_h}h ({total_h} h)"
    return f"{days}d ({total_h} h)"


def format_cme_eta_phrase(hours_until: float, eta_iso: str = "") -> str:
    """Format a consistent CME arrival/impact-window status phrase with days+hours."""
    h = float(hours_until)
    if h > 0.0:
        dur = format_hours_days(h)
        if len(eta_iso) >= 16:
            return f"ETA in ~{dur} ({eta_iso[5:16]} UTC)"
        return f"ETA in ~{dur}"
    if h >= -6.0:
        return f"Arriving / impact window active ({format_hours_days(abs(h))} past nominal ETA)"
    return f"Impact window passed {format_hours_days(abs(h))} ago"
