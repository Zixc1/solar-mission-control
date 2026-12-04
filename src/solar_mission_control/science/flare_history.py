"""Trailing flare-history and cumulative flare index diagnostics (context-only)."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Dict, Optional, Sequence, Tuple

from solar_mission_control.core.clock import ensure_utc, utcnow
from solar_mission_control.processing.timestamps import parse_utc_timestamp

_CLASS_WEIGHT = {"A": 0.01, "B": 0.1, "C": 1.0, "M": 10.0, "X": 100.0}
_CLASS_RANK = {"A": 1, "B": 2, "C": 3, "M": 4, "X": 5}


def _parse_goes_class(cls_raw: Any) -> Tuple[str, float, float]:
    s = str(cls_raw or "").strip().upper()
    if not s or s[0] not in _CLASS_WEIGHT:
        return "", 0.0, 0.0
    letter = s[0]
    try:
        mag = float(s[1:]) if len(s) > 1 else 1.0
    except ValueError:
        mag = 1.0
    return letter, mag, _CLASS_WEIGHT[letter] * max(0.0, mag)


def summarize_flare_history(
    flares: Sequence[Dict[str, Any]],
    *,
    reference_time: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Summarize trailing 24h and 72h flare counts and cumulative GOES flare index."""
    now = ensure_utc(reference_time) if reference_time is not None else utcnow()
    cut_24h = now - timedelta(hours=24)
    cut_72h = now - timedelta(hours=72)

    c_24 = 0
    m_24 = 0
    x_24 = 0
    m_plus_72 = 0
    cfi_24 = 0.0
    strongest_rank: Tuple[int, float, str] = (0, 0.0, "None")

    for f in flares or ():
        if not isinstance(f, dict):
            continue
        dt = parse_utc_timestamp(f.get("peak_time") or f.get("begin_time") or f.get("end_time"))
        if dt is None or dt > now + timedelta(minutes=15) or dt < cut_72h:
            continue
        letter, mag, weight = _parse_goes_class(f.get("class_type"))
        if not letter:
            continue
        if letter in ("M", "X"):
            m_plus_72 += 1
        if dt >= cut_24h:
            cfi_24 += weight
            if letter == "C":
                c_24 += 1
            elif letter == "M":
                m_24 += 1
            elif letter == "X":
                x_24 += 1
            rank = (_CLASS_RANK[letter], mag, f"{letter}{mag:g}")
            if rank[:2] > strongest_rank[:2]:
                strongest_rank = rank

    return {
        "c_count_24h": c_24,
        "m_count_24h": m_24,
        "x_count_24h": x_24,
        "m_plus_count_24h": m_24 + x_24,
        "m_plus_count_72h": m_plus_72,
        "cumulative_flare_index_24h": round(cfi_24, 2),
        "strongest_class_24h": strongest_rank[2] if strongest_rank[0] > 0 else "None",
    }
