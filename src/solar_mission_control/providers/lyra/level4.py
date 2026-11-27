"""PROBA2/LYRA Level 4 irradiance science-context adapter (context-only)."""

from __future__ import annotations

from typing import Any, Dict, List

from solar_mission_control.domain.enums import ProductStatus
from solar_mission_control.providers.product_result import ProductResult
from solar_mission_control.transport.client import TransportClient

LYRA_URL = "https://proba2.sidc.be/lyra/data/bsd/latest.json"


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
