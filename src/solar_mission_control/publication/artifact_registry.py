"""Artifact SHA-256 hashing and manifest registry for published releases."""

from __future__ import annotations

import hashlib
import mimetypes
from pathlib import Path
from typing import Dict, List, Tuple

from solar_mission_control.domain.snapshots import ArtifactEntry

_MEDIA_OVERRIDES: Dict[str, str] = {
    ".json": "application/json; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".txt": "text/plain; charset=utf-8",
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".svg": "image/svg+xml",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".webmanifest": "application/manifest+json",
}


class ArtifactRegistry:
    """Collects deterministic SHA-256 digests and sizes for all artifacts in a release."""

    def __init__(self, release_root: Path, public_artifacts: bool = False) -> None:
        self.release_root = release_root
        self.public_artifacts = public_artifacts
        self._entries: List[ArtifactEntry] = []

    def register_file(self, name: str, path: Path) -> ArtifactEntry:
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        rel = path.relative_to(self.release_root).as_posix()
        suffix = path.suffix.lower()
        media = _MEDIA_OVERRIDES.get(suffix) or mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        entry = ArtifactEntry(
            name=name,
            relative_path=rel,
            media_type=media,
            sha256=digest,
            size_bytes=len(data),
            visibility="public" if self.public_artifacts else "private",
        )
        self._entries.append(entry)
        return entry

    def entries(self) -> Tuple[ArtifactEntry, ...]:
        return tuple(self._entries)
