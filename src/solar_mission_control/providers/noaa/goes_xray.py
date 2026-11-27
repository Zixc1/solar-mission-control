"""NOAA SWPC GOES X-ray adapter (preserves NaN for missing short/long channels)."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Any, Dict, List, Tuple

from solar_mission_control.domain.enums import ProductStatus
from solar_mission_control.domain.telemetry import XRayData
from solar_mission_control.processing.finite_numbers import MISSING, as_float, is_finite_number
from solar_mission_control.processing.timestamps import parse_utc_timestamp
from solar_mission_control.providers.noaa.endpoints import NOAA_ENDPOINTS
from solar_mission_control.providers.noaa.schemas import validate_swpc_list
from solar_mission_control.providers.product_result import ProductResult
from solar_mission_control.transport.client import TransportClient
from solar_mission_control.transport.fetch_result import FetchResult


def parse_goes_xray_payload(fetch: FetchResult) -> ProductResult[List[XRayData]]:
    """Parse GOES XRS records without ever fabricating 0.0 for missing channels."""
    if not fetch.ok:
        return ProductResult.from_transport_failure("noaa", "xray", fetch, [])
    ok_schema, rows, err = validate_swpc_list(fetch.data, ("time_tag",))
    if not ok_schema:
        return ProductResult(
            provider="noaa",
            product="xray",
            transport_status=fetch.status,
            product_status=ProductStatus.INVALID_SCHEMA,
            records=[],
            retrieved_at=fetch.retrieved_at,
            provider_issued_at=fetch.provider_issued_at,
            payload_hash=fetch.payload_hash,
            error=err,
        )

    grouped: Dict[Tuple[datetime, str], Dict[str, float]] = defaultdict(dict)
    invalid = 0
    for item in rows:
        ts = parse_utc_timestamp(item.get("time_tag"))
        if ts is None:
            invalid += 1
            continue
        flux = as_float(item.get("flux"), MISSING)
        energy = str(item.get("energy") or "").strip().lower()
        sat = str(item.get("satellite") or "GOES")
        if not is_finite_number(flux):
            invalid += 1
            continue
        if "0.05-0.4" in energy or "short" in energy or "xrsa" in energy:
            grouped[(ts, sat)]["short"] = flux
        elif "0.1-0.8" in energy or "long" in energy or "xrsb" in energy:
            grouped[(ts, sat)]["long"] = flux
        else:
            invalid += 1

    records: List[XRayData] = []
    for (ts, sat), channels in sorted(grouped.items(), key=lambda pair: pair[0][0]):
        records.append(
            XRayData(
                timestamp=ts,
                flux_short=channels.get("short", MISSING),
                flux_long=channels.get("long", MISSING),
                satellite=sat,
                retrieved_at=fetch.retrieved_at,
                provider_issued_at=fetch.provider_issued_at,
                payload_hash=fetch.payload_hash,
            )
        )

    status = ProductStatus.VALID if records else ProductStatus.EMPTY
    return ProductResult(
        provider="noaa",
        product="xray",
        transport_status=fetch.status,
        product_status=status,
        records=records,
        retrieved_at=fetch.retrieved_at,
        provider_issued_at=fetch.provider_issued_at,
        payload_hash=fetch.payload_hash,
        valid_count=len(records),
        invalid_count=invalid,
    )


def fetch_goes_xray(client: TransportClient, url: str | None = None) -> ProductResult[List[XRayData]]:
    fetch = client.fetch_json(url or NOAA_ENDPOINTS["goes_xray"], provider="noaa", product="xray")
    return parse_goes_xray_payload(fetch)
