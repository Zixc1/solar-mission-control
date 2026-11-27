"""Online SQLite backup and verified restore utilities."""

from __future__ import annotations

import shutil
import sqlite3
from contextlib import closing
from pathlib import Path

from solar_mission_control.core.exceptions import StorageError
from solar_mission_control.storage.database import Database


def backup_database(source_db: Database, dest_path: str | Path) -> Path:
    """Create a consistent online backup copy using SQLite's native backup API."""
    target = Path(dest_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_target = target.with_suffix(target.suffix + ".tmp")
    try:
        with source_db.connect(readonly=True) as src, closing(sqlite3.connect(str(tmp_target))) as dst:
            src.backup(dst)
        if target.exists():
            target.unlink()
        shutil.move(str(tmp_target), str(target))
    except Exception as exc:
        if tmp_target.exists():
            tmp_target.unlink()
        raise StorageError(f"Database backup failed: {exc}") from exc

    backed = Database(target)
    if not backed.integrity_check():
        raise StorageError(f"Backup integrity check failed for {target}")
    return target


def restore_database(backup_path: str | Path, target_path: str | Path) -> Database:
    """Verify backup integrity and restore atomically onto ``target_path``."""
    src_path = Path(backup_path)
    if not src_path.is_file():
        raise StorageError(f"Backup file not found: {src_path}")
    src_db = Database(src_path)
    if not src_db.integrity_check():
        raise StorageError(f"Refusing to restore corrupt backup: {src_path}")
    dest = Path(target_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    backup_database(src_db, dest)
    return Database(dest)
