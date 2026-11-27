"""NOAA SWPC operational alerts and bulletins adapter."""

from __future__ import annotations

from typing import Any, Dict, List

from solar_mission_control.domain.enums import ProductStatus
from solar_mission_control.processing.normalization import get_key
from solar_mission_control.providers.noaa.endpoints import NOAA_ENDPOINTS
from solar_mission_control.providers.noaa.schemas import validate_swpc_list
from solar_mission_control.providers.product_result import ProductResult
from solar_mission_control.transport.client import TransportClient
from solar_mission_control.transport.fetch_result import FetchResult


def parse_swpc_alerts_payload(fetch: FetchResult) -> ProductResult[List[Dict[str, Any]]]:
    if not fetch.ok:
        return ProductResult.from_transport_failure("noaa", "swpc_alerts", fetch, [])
    ok_schema, rows, err = validate_swpc_list(fetch.data, ("product_id", "message"))
    if not ok_schema:
        return ProductResult(
            provider="noaa",
            product="swpc_alerts",
            transport_status=fetch.status,
            product_status=ProductStatus.INVALID_SCHEMA,
            records=[],
            retrieved_at=fetch.retrieved_at,
            payload_hash=fetch.payload_hash,
            error=err,
        )
    records = [
        {
            "product_id": str(get_key(r, "product_id", default="")),
            "issue_datetime": get_key(r, "issue_datetime"),
            "message": str(get_key(r, "message", default="")),
        }
        for r in rows
    ]
    return ProductResult(
        provider="noaa",
        product="swpc_alerts",
        transport_status=fetch.status,
        product_status=ProductStatus.VALID if records else ProductStatus.EMPTY,
        records=records,
        retrieved_at=fetch.retrieved_at,
        provider_issued_at=fetch.provider_issued_at,
        payload_hash=fetch.payload_hash,
        valid_count=len(records),
    )


def fetch_swpc_alerts(client: TransportClient, url: str | None = None) -> ProductResult[List[Dict[str, Any]]]:
    fetch = client.fetch_json(url or NOAA_ENDPOINTS["alerts"], provider="noaa", product="swpc_alerts")
    return parse_swpc_alerts_payload(fetch)
