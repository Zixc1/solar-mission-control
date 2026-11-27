"""NOAA SWPC 10.7 cm radio flux (F10.7) adapter."""

from __future__ import annotations

from typing import Any, Dict, List

from solar_mission_control.domain.enums import ProductStatus
from solar_mission_control.processing.finite_numbers import as_optional_float
from solar_mission_control.processing.normalization import get_key
from solar_mission_control.providers.noaa.endpoints import NOAA_ENDPOINTS
from solar_mission_control.providers.noaa.schemas import validate_swpc_list
from solar_mission_control.providers.product_result import ProductResult
from solar_mission_control.transport.client import TransportClient
from solar_mission_control.transport.fetch_result import FetchResult


def parse_f107_payload(fetch: FetchResult) -> ProductResult[List[Dict[str, Any]]]:
    if not fetch.ok:
        return ProductResult.from_transport_failure("noaa", "f107", fetch, [])
    ok_schema, rows, err = validate_swpc_list(fetch.data, ("time_tag", "flux"))
    if not ok_schema:
        return ProductResult(
            provider="noaa",
            product="f107",
            transport_status=fetch.status,
            product_status=ProductStatus.INVALID_SCHEMA,
            records=[],
            retrieved_at=fetch.retrieved_at,
            payload_hash=fetch.payload_hash,
            error=err,
        )
    records = []
    invalid = 0
    for r in rows:
        flux = as_optional_float(get_key(r, "flux"))
        if flux is None:
            invalid += 1
            continue
        records.append({
            "time_tag": get_key(r, "time_tag"),
            "flux": flux,
            "units": "sfu",
        })
    return ProductResult(
        provider="noaa",
        product="f107",
        transport_status=fetch.status,
        product_status=ProductStatus.VALID if records else ProductStatus.EMPTY,
        records=records,
        retrieved_at=fetch.retrieved_at,
        provider_issued_at=fetch.provider_issued_at,
        payload_hash=fetch.payload_hash,
        valid_count=len(records),
        invalid_count=invalid,
    )


def fetch_f107(client: TransportClient, url: str | None = None) -> ProductResult[List[Dict[str, Any]]]:
    fetch = client.fetch_json(url or NOAA_ENDPOINTS["f107"], provider="noaa", product="f107")
    return parse_f107_payload(fetch)
