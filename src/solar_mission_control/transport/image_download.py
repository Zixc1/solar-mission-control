"""Bounded solar imagery download helper with content-type and size verification."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import requests

from solar_mission_control.core.clock import utcnow_iso
from solar_mission_control.core.exceptions import NetworkDisabledError
from solar_mission_control.domain.provenance import payload_sha256
from solar_mission_control.processing.timestamps import parse_http_datetime
from solar_mission_control.transport.redaction import redact_url

MAX_IMAGE_BYTES = 15 * 1024 * 1024
ALLOWED_IMAGE_PREFIXES = ("image/png", "image/jpeg", "image/jpg", "image/gif", "image/webp")


@dataclass(frozen=True)
class DownloadedImage:
    key: str
    url: str
    path: Optional[Path]
    ok: bool
    retrieved_at: str
    observation_time_utc: Optional[str] = None
    sha256: Optional[str] = None
    error: Optional[str] = None


def download_image(
    key: str,
    url: str,
    dest_path: Path,
    *,
    timeout_seconds: int = 20,
    network_enabled: bool = True,
    session: Optional[requests.Session] = None,
) -> DownloadedImage:
    """Download a solar image safely with size bounds and content-type checks."""
    safe_url = redact_url(url)
    retrieved = utcnow_iso()
    if not network_enabled:
        raise NetworkDisabledError(f"Image download blocked while network disabled: {safe_url}")

    sess = session or requests.Session()
    try:
        resp = sess.get(url, timeout=timeout_seconds)
        if resp.status_code != 200:
            return DownloadedImage(key=key, url=safe_url, path=None, ok=False, retrieved_at=retrieved, error=f"HTTP {resp.status_code}")
        ctype = (resp.headers.get("Content-Type") or "").lower()
        if not any(ctype.startswith(prefix) for prefix in ALLOWED_IMAGE_PREFIXES):
            return DownloadedImage(key=key, url=safe_url, path=None, ok=False, retrieved_at=retrieved, error=f"Unexpected content-type: {ctype}")
        content = resp.content
        if not content or len(content) > MAX_IMAGE_BYTES:
            return DownloadedImage(key=key, url=safe_url, path=None, ok=False, retrieved_at=retrieved, error="Image empty or exceeds size limit")
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        dest_path.write_bytes(content)
        obs_time = parse_http_datetime(resp.headers.get("Last-Modified"))
        return DownloadedImage(
            key=key,
            url=safe_url,
            path=dest_path,
            ok=True,
            retrieved_at=retrieved,
            observation_time_utc=obs_time,
            sha256=payload_sha256(content),
        )
    except requests.RequestException as exc:
        return DownloadedImage(key=key, url=safe_url, path=None, ok=False, retrieved_at=retrieved, error=type(exc).__name__)
