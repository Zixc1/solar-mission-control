"""NOAA SWPC solar active regions adapter."""

from __future__ import annotations

from typing import Any, Dict, List

from solar_mission_control.domain.enums import ProductStatus
from solar_mission_control.processing.finite_numbers import as_int, as_optional_float
from solar_mission_control.processing.normalization import get_key
from solar_mission_control.providers.noaa.endpoints import NOAA_ENDPOINTS
from solar_mission_control.providers.noaa.schemas import validate_swpc_list
from solar_mission_control.providers.product_result import ProductResult
from solar_mission_control.transport.client import TransportClient
from solar_mission_control.transport.fetch_result import FetchResult


def parse_active_regions_payload(fetch: FetchResult) -> ProductResult[List[Dict[str, Any]]]:
    if not fetch.ok:
        return ProductResult.from_transport_failure("noaa", "active_regions", fetch, [])
    ok_schema, rows, err = validate_swpc_list(fetch.data, ("region", "observed_date"))
    if not ok_schema:
        return ProductResult(
            provider="noaa",
            product="active_regions",
            transport_status=fetch.status,
            product_status=ProductStatus.INVALID_SCHEMA,
            records=[],
            retrieved_at=fetch.retrieved_at,
            payload_hash=fetch.payload_hash,
            error=err,
        )
    records = [
        {
            "region": as_int(get_key(r, "region")),
            "observed_date": get_key(r, "observed_date"),
            "location": get_key(r, "location", default=""),
            "area": as_optional_float(get_key(r, "area")),
            "mag_class": get_key(r, "mag_class", default=""),
            "spot_class": get_key(r, "spot_class", default=""),
            "m_flare_probability": as_optional_float(get_key(r, "m_flare_probability")),
            "x_flare_probability": as_optional_float(get_key(r, "x_flare_probability")),
        }
        for r in rows
    ]
    return ProductResult(
        provider="noaa",
        product="active_regions",
        transport_status=fetch.status,
        product_status=ProductStatus.VALID if records else ProductStatus.EMPTY,
        records=records,
        retrieved_at=fetch.retrieved_at,
        provider_issued_at=fetch.provider_issued_at,
        payload_hash=fetch.payload_hash,
        valid_count=len(records),
    )


def fetch_active_regions(client: TransportClient, url: str | None = None) -> ProductResult[List[Dict[str, Any]]]:
    fetch = client.fetch_json(url or NOAA_ENDPOINTS["active_regions"], provider="noaa", product="active_regions")
    return parse_active_regions_payload(fetch)
