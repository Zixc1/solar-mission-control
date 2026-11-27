"""NOAA SWPC GOES integral proton adapter (preserves NaN for missing energy channels)."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Dict, List, Tuple

from solar_mission_control.domain.enums import ProductStatus
from solar_mission_control.domain.telemetry import ProtonData
from solar_mission_control.processing.finite_numbers import MISSING, as_float, is_finite_number
from solar_mission_control.processing.timestamps import parse_utc_timestamp
from solar_mission_control.providers.noaa.endpoints import NOAA_ENDPOINTS
from solar_mission_control.providers.noaa.schemas import validate_swpc_list
from solar_mission_control.providers.product_result import ProductResult
from solar_mission_control.transport.client import TransportClient
from solar_mission_control.transport.fetch_result import FetchResult


def parse_goes_protons_payload(fetch: FetchResult) -> ProductResult[List[ProtonData]]:
    """Parse GOES integral proton records without coercing missing channels to 0.0."""
    if not fetch.ok:
        return ProductResult.from_transport_failure("noaa", "protons", fetch, [])
    ok_schema, rows, err = validate_swpc_list(fetch.data, ("time_tag",))
    if not ok_schema:
        return ProductResult(
            provider="noaa",
            product="protons",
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
        if not is_finite_number(flux):
            invalid += 1
            continue
        energy = str(item.get("energy") or "").replace(" ", "").lower()
        sat = str(item.get("satellite") or "GOES")
        if ">=10mev" in energy or "10mev" in energy:
            grouped[(ts, sat)]["flux_10mev"] = flux
        elif ">=50mev" in energy or "50mev" in energy:
            grouped[(ts, sat)]["flux_50mev"] = flux
        elif ">=100mev" in energy or "100mev" in energy:
            grouped[(ts, sat)]["flux_100mev"] = flux

    records: List[ProtonData] = []
    for (ts, sat), channels in sorted(grouped.items(), key=lambda pair: pair[0][0]):
        records.append(
            ProtonData(
                timestamp=ts,
                flux_10mev=channels.get("flux_10mev", MISSING),
                flux_50mev=channels.get("flux_50mev", MISSING),
                flux_100mev=channels.get("flux_100mev", MISSING),
                satellite=sat,
                retrieved_at=fetch.retrieved_at,
                provider_issued_at=fetch.provider_issued_at,
                payload_hash=fetch.payload_hash,
            )
        )

    status = ProductStatus.VALID if records else ProductStatus.EMPTY
    return ProductResult(
        provider="noaa",
        product="protons",
        transport_status=fetch.status,
        product_status=status,
        records=records,
        retrieved_at=fetch.retrieved_at,
        provider_issued_at=fetch.provider_issued_at,
        payload_hash=fetch.payload_hash,
        valid_count=len(records),
        invalid_count=invalid,
    )


def fetch_goes_protons(client: TransportClient, url: str | None = None) -> ProductResult[List[ProtonData]]:
    fetch = client.fetch_json(url or NOAA_ENDPOINTS["goes_protons"], provider="noaa", product="protons")
    return parse_goes_protons_payload(fetch)
