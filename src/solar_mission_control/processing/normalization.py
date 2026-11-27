"""Normalization helpers for NOAA SWPC tabular vs object JSON payloads."""

from __future__ import annotations

from typing import Any, Dict, List, Optional


def normalise_swpc_product(raw: Any) -> List[Dict[str, Any]]:
    """Convert NOAA SWPC either-list-of-lists-with-header or list-of-dicts into list-of-dicts."""
    if not isinstance(raw, list) or not raw:
        return []
    first = raw[0]
    if isinstance(first, dict):
        return [item for item in raw if isinstance(item, dict)]
    if isinstance(first, list):
        headers = [str(col).strip() for col in first]
        rows: List[Dict[str, Any]] = []
        for entry in raw[1:]:
            if not isinstance(entry, list):
                continue
            row = {headers[i]: entry[i] for i in range(min(len(headers), len(entry)))}
            rows.append(row)
        return rows
    return []


def get_key(mapping: Dict[str, Any], *candidates: str, default: Any = None) -> Any:
    """Case-insensitive multi-alias lookup helper."""
    if not isinstance(mapping, dict):
        return default
    for key in candidates:
        if key in mapping and mapping[key] is not None:
            return mapping[key]
    lowered = {str(k).lower(): v for k, v in mapping.items()}
    for key in candidates:
        lk = key.lower()
        if lk in lowered and lowered[lk] is not None:
            return lowered[lk]
    return default


def normalize_l1_source_name(raw: Optional[str]) -> str:
    """Normalize L1 spacecraft identifiers (DSCOVR, ACE, SOLAR-1/SOLAR1, IMAP)."""
    text = (raw or "").strip().upper()
    if not text:
        return "UNKNOWN"
    aliases = {
        "SOLAR1": "SOLAR-1",
        "SWFO-L1": "SOLAR-1",
        "SWFOL1": "SOLAR-1",
        "DSCOVR": "DSCOVR",
        "ACE": "ACE",
        "IMAP": "IMAP",
    }
    return aliases.get(text, text)
