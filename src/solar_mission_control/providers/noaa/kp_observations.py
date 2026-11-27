"""NOAA SWPC planetary Kp observation adapter."""

from __future__ import annotations

from typing import List

from solar_mission_control.domain.enums import ProductStatus
from solar_mission_control.domain.telemetry import KpObservation
from solar_mission_control.processing.finite_numbers import MISSING, as_float, is_finite_number
from solar_mission_control.processing.normalization import get_key
from solar_mission_control.processing.timestamps import parse_utc_timestamp
from solar_mission_control.providers.noaa.endpoints import NOAA_ENDPOINTS
from solar_mission_control.providers.noaa.schemas import validate_swpc_list
from solar_mission_control.providers.product_result import ProductResult
from solar_mission_control.transport.client import TransportClient
from solar_mission_control.transport.fetch_result import FetchResult


def parse_kp_observations_payload(fetch: FetchResult) -> ProductResult[List[KpObservation]]:
    if not fetch.ok:
        return ProductResult.from_transport_failure("noaa", "kp", fetch, [])
    ok_schema, rows, err = validate_swpc_list(fetch.data, ("time_tag",))
    if not ok_schema:
        return ProductResult(
            provider="noaa",
            product="kp",
            transport_status=fetch.status,
            product_status=ProductStatus.INVALID_SCHEMA,
            records=[],
            retrieved_at=fetch.retrieved_at,
            provider_issued_at=fetch.provider_issued_at,
            payload_hash=fetch.payload_hash,
            error=err,
        )

    records: List[KpObservation] = []
    invalid = 0
    for row in rows:
        ts = parse_utc_timestamp(get_key(row, "time_tag"))
        kp_val = as_float(get_key(row, "kp", "Kp", "kp_index"), MISSING)
        if ts is None or not is_finite_number(kp_val) or not (0.0 <= kp_val <= 9.0):
            invalid += 1
            continue
        obs_cls = str(get_key(row, "observed", default="observed")).strip().lower() or "observed"
        records.append(
            KpObservation(
                timestamp=ts,
                kp=kp_val,
                observation_class=obs_cls,
                source="NOAA_SWPC",
                retrieved_at=fetch.retrieved_at,
                first_seen_at=fetch.retrieved_at,
                provider_issued_at=fetch.provider_issued_at,
                availability_status="KNOWN",
                payload_hash=fetch.payload_hash,
            )
        )
    records.sort(key=lambda r: r.timestamp)
    return ProductResult(
        provider="noaa",
        product="kp",
        transport_status=fetch.status,
        product_status=ProductStatus.VALID if records else ProductStatus.EMPTY,
        records=records,
        retrieved_at=fetch.retrieved_at,
        provider_issued_at=fetch.provider_issued_at,
        payload_hash=fetch.payload_hash,
        valid_count=len(records),
        invalid_count=invalid,
    )


def fetch_kp_observations(client: TransportClient, url: str | None = None) -> ProductResult[List[KpObservation]]:
    fetch = client.fetch_json(url or NOAA_ENDPOINTS["kp_observations"], provider="noaa", product="kp")
    return parse_kp_observations_payload(fetch)
