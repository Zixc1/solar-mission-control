"""Versioned SQL migration runner supporting both source tree and standalone distribution."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from solar_mission_control.core.clock import utcnow_iso
from solar_mission_control.core.exceptions import MigrationError
from solar_mission_control.storage.database import Database


def _default_migrations_dir() -> Path:
    # Locate migrations/ relative to module tree, cwd, or /app container root
    here = Path(__file__).resolve()
    candidates = [parent / "migrations" for parent in here.parents]
    candidates.extend([Path.cwd() / "migrations", Path("/app/migrations")])
    for candidate in candidates:
        if (candidate / "manifest.json").is_file():
            return candidate
    raise MigrationError("Could not locate migrations/manifest.json")


def _load_migration_files(migrations_dir: Optional[Path] = None) -> Tuple[int, List[Tuple[int, str, str, str]]]:
    """Return ``(target_version, [(version, migration_id, sql_text, checksum), ...])``."""
    # Support embedded standalone migrations if present
    import solar_mission_control as pkg
    embedded = getattr(pkg, "_EMBEDDED_MIGRATIONS", None)
    if migrations_dir is None and isinstance(embedded, dict) and "manifest.json" in embedded:
        manifest = json.loads(embedded["manifest.json"])
        entries = []
        for item in manifest["migrations"]:
            sql = embedded[item["file"]]
            digest = hashlib.sha256(sql.encode("utf-8")).hexdigest()
            entries.append((int(item["version"]), str(item["migration_id"]), sql, digest))
        return int(manifest["schema_version"]), entries

    mdir = migrations_dir or _default_migrations_dir()
    manifest_path = mdir / "manifest.json"
    if not manifest_path.is_file():
        raise MigrationError(f"Migration manifest not found: {manifest_path}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    entries = []
    for item in manifest["migrations"]:
        sql_path = mdir / item["file"]
        if not sql_path.is_file():
            raise MigrationError(f"Migration SQL file missing: {sql_path}")
        sql = sql_path.read_text(encoding="utf-8")
        digest = hashlib.sha256(sql.encode("utf-8")).hexdigest()
        entries.append((int(item["version"]), str(item["migration_id"]), sql, digest))
    entries.sort(key=lambda e: e[0])
    return int(manifest["schema_version"]), entries


def _split_sql_statements(sql: str) -> List[str]:
    """Split a migration SQL script into individual statements for transactional execution."""
    statements: List[str] = []
    buf: List[str] = []
    for line in sql.splitlines():
        stripped = line.strip()
        if not buf and (not stripped or stripped.startswith("--")):
            continue
        buf.append(line)
        candidate = "\n".join(buf)
        if sqlite3.complete_statement(candidate):
            cleaned = candidate.strip()
            if cleaned:
                statements.append(cleaned)
            buf = []
    tail = "\n".join(buf).strip()
    if tail:
        statements.append(tail)
    return statements


class MigrationRunner:
    """Idempotent numbered SQLite migration runner with checksum verification."""

    def __init__(self, db: Database, migrations_dir: Optional[Path] = None) -> None:
        self.db = db
        self.migrations_dir = migrations_dir

    def get_schema_version(self) -> int:
        with self.db.connect(readonly=False) as conn:
            row = conn.execute("PRAGMA user_version").fetchone()
            return int(row[0]) if row else 0

    def applied_migrations(self) -> List[Dict[str, Any]]:
        with self.db.connect(readonly=False) as conn:
            exists = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='schema_migrations'"
            ).fetchone()
            if not exists:
                return []
            rows = conn.execute(
                "SELECT version, migration_id, checksum, applied_at FROM schema_migrations ORDER BY version"
            ).fetchall()
            return [dict(r) for r in rows]

    def migrate(
        self,
        *,
        on_before_commit: Optional[Callable[[int, str], None]] = None,
    ) -> List[str]:
        """Apply all pending migrations atomically and return newly applied migration IDs."""
        target_version, entries = _load_migration_files(self.migrations_dir)
        newly_applied: List[str] = []

        with self.db.connect(readonly=False) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version INTEGER PRIMARY KEY,
                    migration_id TEXT NOT NULL UNIQUE,
                    checksum TEXT NOT NULL,
                    applied_at TEXT NOT NULL
                )
                """
            )
            conn.commit()
            existing = {
                int(r["version"]): dict(r)
                for r in conn.execute("SELECT version, migration_id, checksum FROM schema_migrations").fetchall()
            }

            for version, mig_id, sql, checksum in entries:
                if version in existing:
                    if existing[version]["checksum"] != checksum:
                        raise MigrationError(
                            f"Checksum mismatch on applied migration {mig_id} (v{version})"
                        )
                    continue
                orig_iso = conn.isolation_level
                try:
                    conn.isolation_level = None
                    conn.execute("BEGIN IMMEDIATE")
                    for stmt in _split_sql_statements(sql):
                        conn.execute(stmt)
                    conn.execute(
                        "INSERT INTO schema_migrations (version, migration_id, checksum, applied_at) VALUES (?, ?, ?, ?)",
                        (version, mig_id, checksum, utcnow_iso()),
                    )
                    conn.execute(f"PRAGMA user_version = {int(version)}")
                    if on_before_commit is not None:
                        on_before_commit(version, mig_id)
                    conn.execute("COMMIT")
                    newly_applied.append(mig_id)
                except sqlite3.Error as exc:
                    try:
                        conn.execute("ROLLBACK")
                    except sqlite3.Error:
                        pass
                    raise MigrationError(f"Failed applying migration {mig_id}: {exc}") from exc
                except Exception:
                    try:
                        conn.execute("ROLLBACK")
                    except sqlite3.Error:
                        pass
                    raise
                finally:
                    conn.isolation_level = orig_iso

            if self.get_schema_version() < target_version and entries:
                conn.execute(f"PRAGMA user_version = {int(target_version)}")
                conn.commit()

        return newly_applied
