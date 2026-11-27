"""Explicit SQLite transaction context manager with automatic rollback on failure."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from typing import Iterator

from solar_mission_control.storage.database import Database


@contextmanager
def transaction(db: Database) -> Iterator[sqlite3.Connection]:
    """Execute SQLite writes atomically inside a single transaction."""
    with db.connect(readonly=False) as conn:
        try:
            conn.execute("BEGIN")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
