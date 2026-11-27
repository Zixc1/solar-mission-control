"""Explicit public vs private artifact access and symlink confinement policy."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from solar_mission_control.core.exceptions import SecurityPolicyError


@dataclass(frozen=True)
class ArtifactPolicy:
    """Enforces boundary isolation between private operational files and published outputs."""

    private_dir: Path
    published_dir: Path
    public_artifacts: bool = False
    require_auth_for_artifacts: bool = False

    def assert_within_published(self, candidate: str | Path) -> Path:
        """Resolve symlinks and verify ``candidate`` stays strictly inside ``published_dir``."""
        pub_root = self.published_dir.resolve()
        priv_root = self.private_dir.resolve()
        resolved = Path(candidate).resolve()

        # Block anything inside private_dir explicitly
        try:
            resolved.relative_to(priv_root)
            raise SecurityPolicyError(f"Access to private runtime artifact denied: {resolved}")
        except ValueError:
            pass

        try:
            resolved.relative_to(pub_root)
        except ValueError as exc:
            raise SecurityPolicyError(f"Path escapes published root ({pub_root}): {candidate}") from exc
        return resolved

    def is_artifact_readable(self, rel_path: str, authenticated: bool) -> bool:
        """Check whether an artifact under published/ may be returned for the request."""
        norm = rel_path.replace("\\", "/").lstrip("/")
        if norm.startswith("static/"):
            return True
        if self.require_auth_for_artifacts and not authenticated:
            return False
        if not self.public_artifacts and not authenticated:
            # In non-public artifact mode, release artifacts require auth unless public_artifacts=True
            return False
        return True
