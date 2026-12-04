"""Atomic release staging, publication pointer management, and read-only PublishedState loading."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from solar_mission_control.core.clock import utcnow_iso
from solar_mission_control.core.exceptions import PublicationError
from solar_mission_control.domain.snapshots import (
    ArtifactEntry,
    PublicationManifest,
    PublishedState,
    ReportSnapshot,
)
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

    def cleanup_stale_staging(self) -> int:
        """Remove any orphan staging directories/files left by interrupted publications."""
        if not self.staging_dir.is_dir():
            return 0
        cleaned = 0
        for entry in list(self.staging_dir.iterdir()):
            try:
                if entry.is_dir() and not entry.is_symlink():
                    shutil.rmtree(entry)
                else:
                    entry.unlink()
                cleaned += 1
            except OSError:
                continue
        return cleaned

    def load_published_state(self) -> Optional[PublishedState]:
        """Reconstruct immutable PublishedState from current.json on startup (read-only)."""
        if not self.current_pointer_path.is_file():
            return None
        try:
            pointer = json.loads(self.current_pointer_path.read_text(encoding="utf-8"))
            if not isinstance(pointer, dict):
                return None
            pub_root = self.published_dir.resolve()
            snap_rel = str(pointer.get("snapshot_path") or "").lstrip("/")
            if not snap_rel:
                return None
            snap_path = (pub_root / snap_rel).resolve()
            snap_path.relative_to(pub_root)
            if not snap_path.is_file():
                return None
            raw_snap = json.loads(snap_path.read_text(encoding="utf-8"))
            if not isinstance(raw_snap, dict):
                return None

            run_id = str(raw_snap.get("run_id") or pointer.get("run_id") or "")
            generated_at = str(raw_snap.get("generated_at") or pointer.get("published_at") or "")
            schema_version = str(raw_snap.get("schema_version") or "6.0")
            body = {
                k: v
                for k, v in raw_snap.items()
                if k not in {"schema_version", "run_id", "generated_at", "content_hash"}
            }
            snapshot = ReportSnapshot(
                run_id=run_id,
                generated_at=generated_at,
                data=body,
                schema_version=schema_version,
            )

            pub_id = str(pointer.get("publication_id") or "")
            pub_ts = str(pointer.get("published_at") or generated_at)
            release_rel = str(pointer.get("release_dir") or f"releases/{pub_id}").lstrip("/")
            manifest_path = (pub_root / release_rel / "publication_manifest.json").resolve()
            manifest_path.relative_to(pub_root)
            if manifest_path.is_file():
                raw_man = json.loads(manifest_path.read_text(encoding="utf-8"))
                artifacts = tuple(
                    ArtifactEntry(
                        name=str(a.get("name", "")),
                        relative_path=str(a.get("relative_path", "")),
                        media_type=str(a.get("media_type", "application/octet-stream")),
                        sha256=str(a.get("sha256", "")),
                        size_bytes=int(a.get("size_bytes", 0)),
                        visibility=str(a.get("visibility", "private")),
                    )
                    for a in (raw_man.get("artifacts") or [])
                    if isinstance(a, dict)
                )
                manifest = PublicationManifest(
                    publication_id=str(raw_man.get("publication_id") or pub_id),
                    run_id=str(raw_man.get("run_id") or run_id),
                    published_at=str(raw_man.get("published_at") or pub_ts),
                    configuration_hash=str(raw_man.get("configuration_hash") or pointer.get("configuration_hash") or ""),
                    content_hash=str(raw_man.get("content_hash") or snapshot.content_hash),
                    public_artifacts=bool(raw_man.get("public_artifacts", self.public_artifacts)),
                    artifacts=artifacts,
                )
            else:
                manifest = PublicationManifest(
                    publication_id=pub_id,
                    run_id=run_id,
                    published_at=pub_ts,
                    configuration_hash=str(pointer.get("configuration_hash") or ""),
                    content_hash=str(pointer.get("content_hash") or snapshot.content_hash),
                    public_artifacts=self.public_artifacts,
                )
            if not pub_id:
                return None
            return PublishedState(
                publication_id=pub_id,
                snapshot=snapshot,
                manifest=manifest,
                published_at=pub_ts,
            )
        except Exception:
            return None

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
