"""NOAA SWPC 3-hour Kp forecast adapter preserving explicit 3-hour target interval semantics."""

from __future__ import annotations

from datetime import timedelta
from typing import List

from solar_mission_control.domain.enums import ProductStatus, TargetSemantics
from solar_mission_control.domain.forecasts import ExternalForecastPoint
from solar_mission_control.processing.finite_numbers import MISSING, as_float, is_finite_number
from solar_mission_control.processing.normalization import get_key
from solar_mission_control.processing.timestamps import parse_utc_timestamp
from solar_mission_control.providers.noaa.endpoints import NOAA_ENDPOINTS
from solar_mission_control.providers.noaa.schemas import validate_swpc_list
from solar_mission_control.providers.product_result import ProductResult
from solar_mission_control.transport.client import TransportClient
from solar_mission_control.transport.fetch_result import FetchResult


def parse_kp_forecasts_payload(fetch: FetchResult) -> ProductResult[List[ExternalForecastPoint]]:
    if not fetch.ok:
        return ProductResult.from_transport_failure("noaa", "kp_forecast", fetch, [])
    ok_schema, rows, err = validate_swpc_list(fetch.data, ("time_tag",))
    if not ok_schema:
        return ProductResult(
            provider="noaa",
            product="kp_forecast",
            transport_status=fetch.status,
            product_status=ProductStatus.INVALID_SCHEMA,
            records=[],
            retrieved_at=fetch.retrieved_at,
            provider_issued_at=fetch.provider_issued_at,
            payload_hash=fetch.payload_hash,
            error=err,
        )

    records: List[ExternalForecastPoint] = []
    invalid = 0
    issued = fetch.provider_issued_at or fetch.retrieved_at or ""
    for row in rows:
        obs_flag = str(get_key(row, "observed", default="predicted")).strip().lower()
        if obs_flag == "observed":
            continue
        ts = parse_utc_timestamp(get_key(row, "time_tag"))
        kp_val = as_float(get_key(row, "kp", "Kp"), MISSING)
        if ts is None or not is_finite_number(kp_val) or not (0.0 <= kp_val <= 9.0):
            invalid += 1
            continue
        records.append(
            ExternalForecastPoint(
                provider="NOAA_SWPC",
                product="kp_3h_forecast",
                issued_at=issued,
                target_start=ts.isoformat(),
                target_end=(ts + timedelta(hours=3)).isoformat(),
                target_semantics=TargetSemantics.KP_THREE_HOUR_INTERVAL.value,
                value=kp_val,
                retrieved_at=fetch.retrieved_at,
                payload_hash=fetch.payload_hash,
            )
        )
    records.sort(key=lambda r: r.target_start)
    return ProductResult(
        provider="noaa",
        product="kp_forecast",
        transport_status=fetch.status,
        product_status=ProductStatus.VALID if records else ProductStatus.EMPTY,
        records=records,
        retrieved_at=fetch.retrieved_at,
        provider_issued_at=fetch.provider_issued_at,
        payload_hash=fetch.payload_hash,
        valid_count=len(records),
        invalid_count=invalid,
    )


def fetch_kp_forecasts(client: TransportClient, url: str | None = None) -> ProductResult[List[ExternalForecastPoint]]:
    fetch = client.fetch_json(url or NOAA_ENDPOINTS["kp_forecasts"], provider="noaa", product="kp_forecast")
    return parse_kp_forecasts_payload(fetch)
