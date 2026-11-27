"""Content-addressed raw payload archive stored strictly under private/raw_archive/."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

from solar_mission_control.core.clock import utcnow
from solar_mission_control.domain.provenance import payload_sha256
from solar_mission_control.transport.fetch_result import FetchResult
from solar_mission_control.transport.redaction import redact_url


@dataclass(frozen=True)
class ArchivedPayloadRef:
    payload_hash: str
    payload_path: Path
    metadata_path: Path
    provider: str
    product: str


class RawPayloadArchive:
    """Stores immutable raw upstream payloads under YYYY/MM/DD/provider/product/<HASH>.json."""

    def __init__(self, root_dir: str | Path) -> None:
        self.root_dir = Path(root_dir)
        self.root_dir.mkdir(parents=True, exist_ok=True)

    def archive_fetch(self, fetch: FetchResult) -> Optional[ArchivedPayloadRef]:
        if not fetch.ok or fetch.data is None:
            return None
        provider = (fetch.provider or "unknown").replace("/", "_")
        product = (fetch.product or "unknown").replace("/", "_")
        now = utcnow()
        day_dir = self.root_dir / f"{now.year:04d}" / f"{now.month:02d}" / f"{now.day:02d}" / provider / product
        day_dir.mkdir(parents=True, exist_ok=True)

        raw_bytes = fetch.raw_bytes
        if raw_bytes is None:
            raw_bytes = json.dumps(fetch.data, sort_keys=True, default=str).encode("utf-8")
        p_hash = fetch.payload_hash or payload_sha256(raw_bytes)

        payload_path = day_dir / f"{p_hash}.json"
        meta_path = day_dir / f"{p_hash}.metadata.json"

        if not payload_path.exists():
            payload_path.write_bytes(raw_bytes)

        meta: Dict[str, Any] = {
            "payload_hash": p_hash,
            "provider": provider,
            "product": product,
            "url": redact_url(fetch.url),
            "http_status": fetch.http_status,
            "retrieved_at": fetch.retrieved_at,
            "provider_issued_at": fetch.provider_issued_at,
            "content_type": fetch.content_type,
            "size_bytes": len(raw_bytes),
        }
        meta_path.write_text(json.dumps(meta, indent=2, sort_keys=True), encoding="utf-8")
        return ArchivedPayloadRef(
            payload_hash=p_hash,
            payload_path=payload_path,
            metadata_path=meta_path,
            provider=provider,
            product=product,
        )

    def load_by_hash(self, payload_hash: str) -> Optional[Any]:
        matches = list(self.root_dir.rglob(f"{payload_hash}.json"))
        for path in matches:
            if path.name.endswith(".metadata.json"):
                continue
            return json.loads(path.read_text(encoding="utf-8"))
        return None
