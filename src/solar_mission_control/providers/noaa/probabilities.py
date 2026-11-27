"""NOAA SWPC flare and proton event probabilities adapter (nullable on missing values)."""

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


def parse_probabilities_payload(fetch: FetchResult) -> ProductResult[List[Dict[str, Any]]]:
    if not fetch.ok:
        return ProductResult.from_transport_failure("noaa", "flare_probability", fetch, [])
    ok_schema, rows, err = validate_swpc_list(fetch.data, ("date", "m_class_1_day", "x_class_1_day"))
    if not ok_schema:
        return ProductResult(
            provider="noaa",
            product="flare_probability",
            transport_status=fetch.status,
            product_status=ProductStatus.INVALID_SCHEMA,
            records=[],
            retrieved_at=fetch.retrieved_at,
            provider_issued_at=fetch.provider_issued_at,
            payload_hash=fetch.payload_hash,
            error=err,
        )
    records: List[Dict[str, Any]] = []
    for row in rows:
        records.append({
            "date": get_key(row, "date"),
            "c_class_1_day": as_optional_float(get_key(row, "c_class_1_day")),
            "m_class_1_day": as_optional_float(get_key(row, "m_class_1_day")),
            "x_class_1_day": as_optional_float(get_key(row, "x_class_1_day")),
            "protons_10mev_1_day": as_optional_float(get_key(row, "10mev_protons_1_day", "protons_10mev_1_day")),
            "retrieved_at": fetch.retrieved_at,
            "payload_hash": fetch.payload_hash,
        })
    return ProductResult(
        provider="noaa",
        product="flare_probability",
        transport_status=fetch.status,
        product_status=ProductStatus.VALID if records else ProductStatus.EMPTY,
        records=records,
        retrieved_at=fetch.retrieved_at,
        provider_issued_at=fetch.provider_issued_at,
        payload_hash=fetch.payload_hash,
        valid_count=len(records),
    )


def fetch_probabilities(client: TransportClient, url: str | None = None) -> ProductResult[List[Dict[str, Any]]]:
    fetch = client.fetch_json(url or NOAA_ENDPOINTS["probabilities"], provider="noaa", product="flare_probability")
    return parse_probabilities_payload(fetch)
