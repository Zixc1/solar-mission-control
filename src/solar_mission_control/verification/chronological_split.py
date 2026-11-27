"""Expanding-window purged walk-forward chronological splitting (zero look-ahead leakage)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import List, Sequence, Tuple, TypeVar

from solar_mission_control.core.clock import ensure_utc

T = TypeVar("T")


@dataclass(frozen=True)
class PurgedFold:
    fold_index: int
    train_end: datetime
    test_start: datetime
    test_end: datetime
    train_indices: Tuple[int, ...]
    test_indices: Tuple[int, ...]


def purged_walk_forward_splits(
    timestamps: Sequence[datetime],
    *,
    n_splits: int = 3,
    purge_gap_hours: int = 6,
    min_train_size: int = 24,
) -> List[PurgedFold]:
    """Generate strictly chronological expanding folds separated by ``purge_gap_hours``."""
    n = len(timestamps)
    if n < min_train_size + max(2, n_splits):
        return []
    ordered = [ensure_utc(t) for t in timestamps]
    remaining = n - min_train_size
    step = max(1, remaining // max(1, n_splits))
    gap = timedelta(hours=max(1, int(purge_gap_hours)))

    folds: List[PurgedFold] = []
    for fold_idx in range(n_splits):
        split_pos = min_train_size + fold_idx * step
        if split_pos >= n:
            break
        train_end_time = ordered[split_pos - 1]
        test_start_time = train_end_time + gap
        test_end_pos = min(n, split_pos + step)
        train_idx = tuple(range(0, split_pos))
        test_idx = tuple(
            i for i in range(split_pos, test_end_pos)
            if ordered[i] >= test_start_time
        )
        if not test_idx:
            continue
        folds.append(
            PurgedFold(
                fold_index=fold_idx,
                train_end=train_end_time,
                test_start=ordered[test_idx[0]],
                test_end=ordered[test_idx[-1]],
                train_indices=train_idx,
                test_indices=test_idx,
            )
        )
    return folds
