"""STEREO-A beacon solar wind/mag adapter (context-only)."""

from __future__ import annotations

from typing import Any, Dict, List

from solar_mission_control.domain.enums import ProductStatus
from solar_mission_control.processing.finite_numbers import as_optional_float
from solar_mission_control.processing.timestamps import parse_utc_timestamp
from solar_mission_control.providers.product_result import ProductResult
from solar_mission_control.transport.client import TransportClient

STEREO_BEACON_URL = "https://stereo-ssc.nascom.nasa.gov/data/beacon/ahead/plastic/latest.json"


def parse_stereo_beacon_payload(raw: Any) -> List[Dict[str, Any]]:
    """Safely parse STEREO-A beacon JSON records, tolerating malformed entries."""
    if not isinstance(raw, list):
        return []
    out: List[Dict[str, Any]] = []
    for row in raw:
        if not isinstance(row, dict):
            continue
        ts = parse_utc_timestamp(row.get("time_tag") or row.get("timestamp"))
        if ts is None:
            continue
        out.append({
            "timestamp": ts.isoformat(),
            "speed_kms": as_optional_float(row.get("speed") or row.get("proton_speed")),
            "density_cc": as_optional_float(row.get("density") or row.get("proton_density")),
            "bt_nt": as_optional_float(row.get("bt")),
            "source": "STEREO-A",
        })
    return out


def fetch_stereo_beacon(client: TransportClient, url: str = STEREO_BEACON_URL) -> ProductResult[List[Dict[str, Any]]]:
    fetch = client.fetch_json(url, provider="stereo", product="stereo_beacon")
    if not fetch.ok:
        return ProductResult.from_transport_failure("stereo", "stereo_beacon", fetch, [])
    records = parse_stereo_beacon_payload(fetch.data)
    return ProductResult(
        provider="stereo",
        product="stereo_beacon",
        transport_status=fetch.status,
        product_status=ProductStatus.VALID if records else ProductStatus.EMPTY,
        records=records,
        retrieved_at=fetch.retrieved_at,
        provider_issued_at=fetch.provider_issued_at,
        payload_hash=fetch.payload_hash,
        valid_count=len(records),
    )
