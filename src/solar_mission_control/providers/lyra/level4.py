"""PROBA2/LYRA Level 4 irradiance science-context adapter (context-only)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from solar_mission_control.core.clock import utcnow
from solar_mission_control.domain.enums import ProductStatus
from solar_mission_control.providers.product_result import ProductResult
from solar_mission_control.transport.client import TransportClient

LYRA_URL = "https://proba2.sidc.be/lyra/data/bsd/latest.json"
LYRA_LEVEL4_BASE_URLS = (
    "https://proba2.sidc.be/lyra/data/Level4calibrated",
    "http://proba2.sidc.be/lyra/data/Level4calibrated",
)


def fetch_lyra_level4(client: TransportClient, url: str = LYRA_URL) -> ProductResult[List[Dict[str, Any]]]:
    fetch = client.fetch_json(url, provider="lyra", product="lyra_level4")
    if not fetch.ok:
        return ProductResult.from_transport_failure("lyra", "lyra_level4", fetch, [])
    rows = fetch.data if isinstance(fetch.data, list) else []
    return ProductResult(
        provider="lyra",
        product="lyra_level4",
        transport_status=fetch.status,
        product_status=ProductStatus.VALID if rows else ProductStatus.EMPTY,
        records=rows,
        retrieved_at=fetch.retrieved_at,
        provider_issued_at=fetch.provider_issued_at,
        payload_hash=fetch.payload_hash,
        valid_count=len(rows),
    )


def fetch_lyra_level4_png(
    output_dir: str | Path,
    *,
    day: Optional[datetime] = None,
    timeout_seconds: int = 20,
    network_enabled: bool = True,
) -> Optional[Dict[str, Any]]:
    """Fetch PROBA2/LYRA calibrated Level 4 daily context PNG matching v5.8."""
    if not network_enabled:
        return None
    try:
        import requests
    except ImportError:
        return None

    candidates = []
    if day is None:
        candidates.append(("latest", "LyraL4Clatest.png"))
        today = utcnow()
        for offset in range(0, 5):
            stamp = (today - timedelta(days=offset)).strftime("%Y%m%d")
            candidates.append((stamp, f"LyraL4C{stamp}.png"))
    else:
        stamp = day.astimezone(timezone.utc).strftime("%Y%m%d")
        candidates.append((stamp, f"LyraL4C{stamp}.png"))

    png_sig = b"\x89PNG\r\n\x1a\n"
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for label, filename in candidates:
        for base in LYRA_LEVEL4_BASE_URLS:
            url = f"{base}/{filename}"
            try:
                resp = requests.get(url, timeout=timeout_seconds, allow_redirects=True)
                if resp.status_code == 404 or resp.status_code >= 400:
                    continue
                payload = resp.content
            except Exception:
                continue
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if payload.startswith(png_sig) and len(payload) >= 4096 and (not ctype or "png" in ctype or "octet-stream" in ctype):
                if label == "latest":
                    obs_iso = utcnow().isoformat()
                else:
                    try:
                        obs_iso = datetime.strptime(label, "%Y%m%d").replace(tzinfo=timezone.utc).isoformat()
                    except ValueError:
                        obs_iso = None
                dest = out_dir / "proba2_lyra_l4.png"
                dest.write_bytes(payload)
                return {
                    "available": True,
                    "key": "proba2_lyra_l4",
                    "title": "PROBA2/LYRA Level 4 Calibrated Irradiance",
                    "caption": (
                        "One-minute calibrated irradiance for LYRA channels 1-4: Lyman-alpha, Herzberg, "
                        "Aluminium, and Zirconium. Context product only; eclipse/spacecraft artefacts may remain."
                    ),
                    "category": "lyra",
                    "source": "PROBA2 Science Center LYRA",
                    "url": str(resp.url),
                    "filename": filename,
                    "observation_time_utc": obs_iso,
                    "staged_path": str(dest),
                    "bytes": len(payload),
                }
    return None
