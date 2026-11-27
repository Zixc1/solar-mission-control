"""Operational run & publication manifest persistence repository."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from solar_mission_control.domain.snapshots import PublicationManifest
from solar_mission_control.storage.database import Database
from solar_mission_control.storage.transactions import transaction


class RunRepository:
    """Persists run manifests to both SQLite and private/runs/<RUN_ID>/ artifacts."""

    def __init__(self, db: Database, runs_dir: Optional[str | Path] = None) -> None:
        self.db = db
        self.runs_dir = Path(runs_dir) if runs_dir else None
        if self.runs_dir:
            self.runs_dir.mkdir(parents=True, exist_ok=True)

    def save_run(
        self,
        run_id: str,
        *,
        started_at: str,
        completed_at: Optional[str],
        status: str,
        configuration_hash: str,
        input_manifest: Dict[str, Any],
        configuration_redacted: Dict[str, Any],
        assessment_hash: Optional[str] = None,
        assessment: Optional[Dict[str, Any]] = None,
        forecasts: Optional[Dict[str, Any]] = None,
        publication_id: Optional[str] = None,
        publication_manifest: Optional[Dict[str, Any]] = None,
    ) -> None:
        with transaction(self.db) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO operational_runs (
                    run_id, started_at, completed_at, status, configuration_hash,
                    input_manifest_json, configuration_redacted_json,
                    assessment_hash, assessment_json, forecasts_json, publication_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    started_at,
                    completed_at,
                    status,
                    configuration_hash,
                    json.dumps(input_manifest, sort_keys=True, default=str),
                    json.dumps(configuration_redacted, sort_keys=True, default=str),
                    assessment_hash,
                    json.dumps(assessment, sort_keys=True, default=str) if assessment is not None else None,
                    json.dumps(forecasts, sort_keys=True, default=str) if forecasts is not None else None,
                    publication_id,
                ),
            )
        if self.runs_dir is not None:
            rdir = self.runs_dir / run_id
            rdir.mkdir(parents=True, exist_ok=True)
            (rdir / "input_manifest.json").write_text(json.dumps(input_manifest, indent=2, sort_keys=True, default=str), encoding="utf-8")
            (rdir / "configuration.redacted.json").write_text(json.dumps(configuration_redacted, indent=2, sort_keys=True, default=str), encoding="utf-8")
            if assessment is not None:
                (rdir / "assessment.json").write_text(json.dumps(assessment, indent=2, sort_keys=True, default=str), encoding="utf-8")
            if forecasts is not None:
                (rdir / "forecasts.json").write_text(json.dumps(forecasts, indent=2, sort_keys=True, default=str), encoding="utf-8")
            if publication_manifest is not None:
                (rdir / "publication_manifest.json").write_text(json.dumps(publication_manifest, indent=2, sort_keys=True, default=str), encoding="utf-8")

    def get_run(self, run_id: str) -> Optional[Dict[str, Any]]:
        with self.db.connect(readonly=True) as conn:
            row = conn.execute("SELECT * FROM operational_runs WHERE run_id = ?", (run_id,)).fetchone()
        if not row:
            return None
        d = dict(row)
        d["input_manifest"] = json.loads(d.pop("input_manifest_json") or "{}")
        d["configuration_redacted"] = json.loads(d.pop("configuration_redacted_json") or "{}")
        d["assessment"] = json.loads(d.pop("assessment_json")) if d.get("assessment_json") else None
        d["forecasts"] = json.loads(d.pop("forecasts_json")) if d.get("forecasts_json") else None
        return d

    def list_runs(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self.db.connect(readonly=True) as conn:
            rows = conn.execute(
                "SELECT run_id, started_at, completed_at, status, configuration_hash, assessment_hash, publication_id FROM operational_runs ORDER BY started_at DESC LIMIT ?",
                (int(limit),),
            ).fetchall()
        return [dict(r) for r in rows]

    def save_publication_manifest(self, manifest: PublicationManifest) -> None:
        with transaction(self.db) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO publication_manifests
                (publication_id, run_id, published_at, configuration_hash, content_hash, public_artifacts, manifest_json)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    manifest.publication_id,
                    manifest.run_id,
                    manifest.published_at,
                    manifest.configuration_hash,
                    manifest.content_hash,
                    1 if manifest.public_artifacts else 0,
                    json.dumps(manifest.to_dict(), sort_keys=True),
                ),
            )
