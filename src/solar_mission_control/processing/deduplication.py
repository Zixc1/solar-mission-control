"""Time-series deduplication preserving newest retrieved records per timestamp/source."""

from __future__ import annotations

from typing import Callable, List, Sequence, Tuple, TypeVar

T = TypeVar("T")


def deduplicate_by_key(records: Sequence[T], key_fn: Callable[[T], Tuple[object, ...]]) -> List[T]:
    """Deduplicate records by key keeping the latest occurrence in stable sorted order."""
    seen: dict[Tuple[object, ...], T] = {}
    for rec in records:
        seen[key_fn(rec)] = rec
    return list(seen.values())
