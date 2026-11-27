"""Static and release artifact serving constrained strictly to published_dir."""

from __future__ import annotations

import mimetypes
from pathlib import Path
from typing import Tuple

from solar_mission_control.core.exceptions import SecurityPolicyError
from solar_mission_control.publication.artifact_policy import ArtifactPolicy


def resolve_published_artifact(
    policy: ArtifactPolicy,
    rel_url_path: str,
    *,
    authenticated: bool,
) -> Tuple[int, Path | None, str]:
    """Resolve ``rel_url_path`` safely inside ``published_dir`` blocking symlinks outside root."""
    rel = rel_url_path.lstrip("/")
    if rel in {"", "index.html"}:
        # Look up current pointer or serve latest static fallback
        cur = policy.published_dir / "current.json"
        if cur.is_file():
            import json
            ptr = json.loads(cur.read_text(encoding="utf-8"))
            rel = ptr.get("index_path", rel)

    if not policy.is_artifact_readable(rel, authenticated=authenticated):
        return 403, None, "Artifact access requires authentication under current artifact policy"

    candidate = policy.published_dir / rel
    try:
        resolved = policy.assert_within_published(candidate)
    except SecurityPolicyError as exc:
        return 403, None, str(exc)

    if not resolved.is_file():
        return 404, None, "Artifact not found"
    return 200, resolved, mimetypes.guess_type(resolved.name)[0] or "application/octet-stream"
