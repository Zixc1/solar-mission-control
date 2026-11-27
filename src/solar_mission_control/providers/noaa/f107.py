"""NOAA SWPC 10.7 cm radio flux (F10.7) and solar-cycle monthly smooth adapter."""

from __future__ import annotations

import re
from typing import Any, Dict, List

from solar_mission_control.domain.enums import ProductStatus
from solar_mission_control.processing.finite_numbers import as_optional_float
from solar_mission_control.processing.normalization import get_key
from solar_mission_control.processing.timestamps import parse_utc_timestamp
from solar_mission_control.providers.noaa.endpoints import NOAA_ENDPOINTS
from solar_mission_control.providers.noaa.schemas import validate_swpc_list
from solar_mission_control.providers.product_result import ProductResult
from solar_mission_control.transport.client import TransportClient
from solar_mission_control.transport.fetch_result import FetchResult


def parse_f107_payload(fetch: FetchResult) -> ProductResult[List[Dict[str, Any]]]:
    if not fetch.ok:
        return ProductResult.from_transport_failure("noaa", "f107", fetch, [])
    ok_schema, rows, err = validate_swpc_list(fetch.data, ("time_tag", "time-tag", "flux", "f10.7"))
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
        flux = as_optional_float(get_key(r, "flux", "f10.7", "f107"))
        if flux is None:
            invalid += 1
            continue
        records.append({
            "time_tag": get_key(r, "time_tag", "time-tag", "date"),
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


def parse_f107_cycle_payload(fetch: FetchResult) -> ProductResult[List[Dict[str, Any]]]:
    """Parse monthly F10.7 solar-cycle series and compute centered 13-month smooth."""
    if not fetch.ok:
        return ProductResult.from_transport_failure("noaa", "f107_cycle", fetch, [])
    ok_schema, rows, err = validate_swpc_list(fetch.data, ("time-tag", "time_tag", "f10.7", "flux"))
    if not ok_schema:
        return ProductResult(
            provider="noaa",
            product="f107_cycle",
            transport_status=fetch.status,
            product_status=ProductStatus.INVALID_SCHEMA,
            records=[],
            retrieved_at=fetch.retrieved_at,
            payload_hash=fetch.payload_hash,
            error=err,
        )
    parsed: List[Dict[str, Any]] = []
    invalid = 0
    for r in rows:
        tag = str(get_key(r, "time-tag", "time_tag", "date", default="") or "").strip()
        flux = as_optional_float(get_key(r, "f10.7", "f107", "flux"))
        if not tag or flux is None:
            invalid += 1
            continue
        stamp = parse_utc_timestamp(f"{tag}-01") if re.fullmatch(r"\d{4}-\d{2}", tag) else parse_utc_timestamp(tag)
        if stamp is None:
            invalid += 1
            continue
        parsed.append({
            "time_tag": tag,
            "timestamp": stamp.isoformat(),
            "flux": flux,
            "smoothed_13m": None,
            "units": "sfu",
        })
    parsed.sort(key=lambda item: item["timestamp"])
    for idx in range(6, len(parsed) - 6):
        parsed[idx]["smoothed_13m"] = round(
            sum(float(parsed[j]["flux"]) for j in range(idx - 6, idx + 7)) / 13.0,
            2,
        )
    return ProductResult(
        provider="noaa",
        product="f107_cycle",
        transport_status=fetch.status,
        product_status=ProductStatus.VALID if parsed else ProductStatus.EMPTY,
        records=parsed,
        retrieved_at=fetch.retrieved_at,
        provider_issued_at=fetch.provider_issued_at,
        payload_hash=fetch.payload_hash,
        valid_count=len(parsed),
        invalid_count=invalid,
    )


def fetch_f107_cycle(client: TransportClient, url: str | None = None) -> ProductResult[List[Dict[str, Any]]]:
    fetch = client.fetch_json(url or NOAA_ENDPOINTS["f107_cycle"], provider="noaa", product="f107_cycle")
    return parse_f107_cycle_payload(fetch)
