"""Static and release artifact serving constrained strictly to published_dir."""

from __future__ import annotations

import json
import mimetypes
from pathlib import Path
from typing import Optional, Tuple

from solar_mission_control.core.exceptions import SecurityPolicyError
from solar_mission_control.publication.artifact_policy import ArtifactPolicy


_RELEASE_SHORTCUTS = {
    "snapshot.json": "snapshot.json",
    "report_snapshot.json": "snapshot.json",
    "report.txt": "report.txt",
    "report.pdf": "report.pdf",
    "solar_mission_control_report.pdf": "report.pdf",
    "interactive_timeline.html": "interactive_timeline.html",
    "publication_manifest.json": "publication_manifest.json",
}


def resolve_published_artifact_with_publication(
    policy: ArtifactPolicy,
    rel_url_path: str,
    *,
    authenticated: bool,
) -> Tuple[int, Path | None, str, Optional[str]]:
    """Resolve ``rel_url_path`` inside ``published_dir`` and return its publication ID if known."""
    rel = rel_url_path.lstrip("/")
    pub_id: Optional[str] = None
    cur = policy.published_dir / "current.json"
    if rel in {"", "index.html"} or rel in _RELEASE_SHORTCUTS:
        if cur.is_file():
            try:
                ptr = json.loads(cur.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                ptr = {}
            if isinstance(ptr, dict):
                pub_id = ptr.get("publication_id")
                if rel in {"", "index.html"}:
                    rel = str(ptr.get("index_path") or rel)
                else:
                    release_dir = str(ptr.get("release_dir") or "").strip("/")
                    if release_dir:
                        rel = f"{release_dir}/{_RELEASE_SHORTCUTS[rel]}"

    if pub_id is None and rel.startswith("releases/"):
        parts = rel.split("/")
        if len(parts) >= 2 and parts[1]:
            pub_id = parts[1]

    if not policy.is_artifact_readable(rel, authenticated=authenticated):
        return 403, None, "Artifact access requires authentication under current artifact policy", pub_id

    candidate = policy.published_dir / rel
    try:
        resolved = policy.assert_within_published(candidate)
    except SecurityPolicyError as exc:
        return 403, None, str(exc), pub_id

    if not resolved.is_file():
        return 404, None, "Artifact not found", pub_id
    return 200, resolved, mimetypes.guess_type(resolved.name)[0] or "application/octet-stream", pub_id


def resolve_published_artifact(
    policy: ArtifactPolicy,
    rel_url_path: str,
    *,
    authenticated: bool,
) -> Tuple[int, Path | None, str]:
    """Resolve ``rel_url_path`` safely inside ``published_dir`` blocking symlinks outside root."""
    status, resolved, mime, _ = resolve_published_artifact_with_publication(
        policy, rel_url_path, authenticated=authenticated
    )
    return status, resolved, mime
