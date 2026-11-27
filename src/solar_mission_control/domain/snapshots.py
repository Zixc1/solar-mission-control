"""Immutable ReportSnapshot, PublishedState, and Run/Publication manifest models."""

from __future__ import annotations

import copy
import hashlib
import json
from dataclasses import asdict, dataclass, field
from types import MappingProxyType
from typing import Any, Dict, List, Mapping, Optional, Tuple


def freeze_value(value: Any) -> Any:
    """Recursively freeze dicts/lists/sets into read-only structures."""
    if isinstance(value, Mapping):
        return MappingProxyType({k: freeze_value(v) for k, v in value.items()})
    if isinstance(value, list):
        return tuple(freeze_value(v) for v in value)
    if isinstance(value, tuple):
        return tuple(freeze_value(v) for v in value)
    if isinstance(value, set):
        return frozenset(freeze_value(v) for v in value)
    return value


def unfreeze_value(value: Any) -> Any:
    """Convert frozen MappingProxyType/tuple structures back into plain JSON-safe containers."""
    if isinstance(value, Mapping):
        return {k: unfreeze_value(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [unfreeze_value(v) for v in value]
    if isinstance(value, (set, frozenset)):
        return [unfreeze_value(v) for v in sorted(value, key=str)]
    return copy.deepcopy(value)


def canonical_content_hash(payload: Mapping[str, Any]) -> str:
    """Compute a deterministic SHA-256 content hash for snapshot/assessment comparison."""
    plain = unfreeze_value(payload)
    encoded = json.dumps(plain, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


@dataclass(frozen=True)
class ArtifactEntry:
    name: str
    relative_path: str
    media_type: str
    sha256: str
    size_bytes: int
    visibility: str = "private"  # private | public

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class PublicationManifest:
    publication_id: str
    run_id: str
    published_at: str
    configuration_hash: str
    content_hash: str
    public_artifacts: bool
    artifacts: Tuple[ArtifactEntry, ...] = ()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "publication_id": self.publication_id,
            "run_id": self.run_id,
            "published_at": self.published_at,
            "configuration_hash": self.configuration_hash,
            "content_hash": self.content_hash,
            "public_artifacts": self.public_artifacts,
            "artifacts": [a.to_dict() for a in self.artifacts],
        }


class ReportSnapshot:
    """Deeply immutable snapshot representing one complete space weather assessment."""

    __slots__ = ("_data", "_content_hash", "_run_id", "_generated_at", "_schema_version")

    def __init__(
        self,
        run_id: str,
        generated_at: str,
        data: Mapping[str, Any],
        schema_version: str = "6.0",
    ) -> None:
        copied = copy.deepcopy(dict(data))
        object.__setattr__(self, "_run_id", run_id)
        object.__setattr__(self, "_generated_at", generated_at)
        object.__setattr__(self, "_schema_version", schema_version)
        object.__setattr__(self, "_data", freeze_value(copied))
        object.__setattr__(self, "_content_hash", canonical_content_hash(copied))

    def __setattr__(self, name: str, value: Any) -> None:
        raise AttributeError("ReportSnapshot is immutable")

    @property
    def run_id(self) -> str:
        return self._run_id

    @property
    def generated_at(self) -> str:
        return self._generated_at

    @property
    def schema_version(self) -> str:
        return self._schema_version

    @property
    def content_hash(self) -> str:
        return self._content_hash

    @property
    def data(self) -> Mapping[str, Any]:
        return self._data

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": self._schema_version,
            "run_id": self._run_id,
            "generated_at": self._generated_at,
            "content_hash": self._content_hash,
            **unfreeze_value(self._data),
        }


class PublishedState:
    """Immutable read-only state served by HTTP GET endpoints, SSE, and dashboards."""

    __slots__ = ("_publication_id", "_snapshot", "_manifest", "_published_at")

    def __init__(
        self,
        publication_id: str,
        snapshot: ReportSnapshot,
        manifest: PublicationManifest,
        published_at: str,
    ) -> None:
        object.__setattr__(self, "_publication_id", publication_id)
        object.__setattr__(self, "_snapshot", snapshot)
        object.__setattr__(self, "_manifest", manifest)
        object.__setattr__(self, "_published_at", published_at)

    def __setattr__(self, name: str, value: Any) -> None:
        raise AttributeError("PublishedState is immutable")

    @property
    def publication_id(self) -> str:
        return self._publication_id

    @property
    def snapshot(self) -> ReportSnapshot:
        return self._snapshot

    @property
    def manifest(self) -> PublicationManifest:
        return self._manifest

    @property
    def published_at(self) -> str:
        return self._published_at

    def to_dict(self) -> Dict[str, Any]:
        return {
            "publication_id": self._publication_id,
            "published_at": self._published_at,
            "manifest": self._manifest.to_dict(),
            "snapshot": self._snapshot.to_dict(),
        }
