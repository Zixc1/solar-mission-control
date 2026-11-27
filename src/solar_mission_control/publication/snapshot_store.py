"""Atomic release staging, publication pointer management, and read-only PublishedState loading."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from solar_mission_control.core.clock import utcnow_iso
from solar_mission_control.core.exceptions import PublicationError
from solar_mission_control.domain.snapshots import PublicationManifest, PublishedState, ReportSnapshot
from solar_mission_control.publication.artifact_registry import ArtifactRegistry
from solar_mission_control.publication.atomic_writer import atomic_write_json


class SnapshotStore:
    """Publishes releases atomically under published/releases/<ID>/ and updates published/current.json."""

    def __init__(
        self,
        published_dir: str | Path,
        staging_dir: str | Path,
        *,
        keep_releases: int = 20,
        public_artifacts: bool = False,
    ) -> None:
        self.published_dir = Path(published_dir)
        self.staging_dir = Path(staging_dir)
        self.releases_dir = self.published_dir / "releases"
        self.current_pointer_path = self.published_dir / "current.json"
        self.keep_releases = max(1, int(keep_releases))
        self.public_artifacts = public_artifacts
        self.published_dir.mkdir(parents=True, exist_ok=True)
        self.releases_dir.mkdir(parents=True, exist_ok=True)
        self.staging_dir.mkdir(parents=True, exist_ok=True)

    def publish(
        self,
        snapshot: ReportSnapshot,
        publication_id: str,
        configuration_hash: str,
        artifact_writer: Optional[Callable[[Path, ArtifactRegistry], None]] = None,
    ) -> PublishedState:
        """Stage all release artifacts, write release atomically, and swap current.json last."""
        stage_dir = self.staging_dir / publication_id
        if stage_dir.exists():
            shutil.rmtree(stage_dir)
        stage_dir.mkdir(parents=True, exist_ok=True)

        registry = ArtifactRegistry(stage_dir, public_artifacts=self.public_artifacts)
        try:
            snap_file = stage_dir / "snapshot.json"
            atomic_write_json(snap_file, snapshot.to_dict())
            registry.register_file("snapshot", snap_file)

            if artifact_writer is not None:
                artifact_writer(stage_dir, registry)

            pub_ts = utcnow_iso()
            manifest = PublicationManifest(
                publication_id=publication_id,
                run_id=snapshot.run_id,
                published_at=pub_ts,
                configuration_hash=configuration_hash,
                content_hash=snapshot.content_hash,
                public_artifacts=self.public_artifacts,
                artifacts=registry.entries(),
            )
            manifest_file = stage_dir / "publication_manifest.json"
            atomic_write_json(manifest_file, manifest.to_dict())

            target_dir = self.releases_dir / publication_id
            if target_dir.exists():
                shutil.rmtree(target_dir)
            shutil.move(str(stage_dir), str(target_dir))

            pointer = {
                "publication_id": publication_id,
                "run_id": snapshot.run_id,
                "published_at": pub_ts,
                "content_hash": snapshot.content_hash,
                "configuration_hash": configuration_hash,
                "release_dir": f"releases/{publication_id}",
                "snapshot_path": f"releases/{publication_id}/snapshot.json",
                "index_path": f"releases/{publication_id}/index.html",
            }
            atomic_write_json(self.current_pointer_path, pointer)
            self._prune_old_releases(keep=publication_id)
            return PublishedState(
                publication_id=publication_id,
                snapshot=snapshot,
                manifest=manifest,
                published_at=pub_ts,
            )
        except Exception as exc:
            if stage_dir.exists():
                shutil.rmtree(stage_dir, ignore_errors=True)
            if isinstance(exc, PublicationError):
                raise
            raise PublicationError(f"Atomic publication failed for {publication_id}: {exc}") from exc

    def load_current(self) -> Optional[Dict[str, Any]]:
        """Read current.json + snapshot.json strictly read-only."""
        if not self.current_pointer_path.is_file():
            return None
        pointer = json.loads(self.current_pointer_path.read_text(encoding="utf-8"))
        snap_path = self.published_dir / pointer["snapshot_path"]
        if not snap_path.is_file():
            return None
        return {
            "pointer": pointer,
            "snapshot": json.loads(snap_path.read_text(encoding="utf-8")),
        }

    def _prune_old_releases(self, keep: str) -> None:
        dirs = sorted(
            [p for p in self.releases_dir.iterdir() if p.is_dir()],
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        kept = 0
        for d in dirs:
            if d.name == keep or kept < self.keep_releases:
                kept += 1
                continue
            shutil.rmtree(d, ignore_errors=True)
