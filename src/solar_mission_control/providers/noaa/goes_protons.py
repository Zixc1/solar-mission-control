"""NOAA SWPC GOES integral proton adapter (preserves NaN for missing energy channels)."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Dict, List, Optional, Sequence, Tuple

from solar_mission_control.core.clock import ensure_utc, utcnow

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


def _latest_protons_metrics(
    records: Sequence[ProtonData],
    ref_dt: datetime,
    max_age_seconds: int = 3600,
) -> Tuple[Optional[datetime], bool]:
    """Return (latest_valid_ts, is_healthy) for GOES >=10 MeV proton records."""
    valid = [r for r in records if is_finite_number(r.flux_10mev) and float(r.flux_10mev) >= 0.0]
    if not valid:
        return None, False
    latest = max(valid, key=lambda r: r.timestamp)
    age_s = (ref_dt - ensure_utc(latest.timestamp)).total_seconds()
    return latest.timestamp, age_s <= max_age_seconds


def fetch_goes_protons(
    client: TransportClient,
    url: str | None = None,
    *,
    max_age_seconds: int = 3600,
    reference_time: Optional[datetime] = None,
) -> ProductResult[List[ProtonData]]:
    fetch = client.fetch_json(url or NOAA_ENDPOINTS["goes_protons"], provider="noaa", product="protons")
    primary = parse_goes_protons_payload(fetch)
    if url is not None:
        return primary

    ref_dt = ensure_utc(reference_time) if reference_time is not None else utcnow()
    p_ts, p_healthy = _latest_protons_metrics(primary.records, ref_dt, max_age_seconds)
    if primary.product_status == ProductStatus.VALID and p_healthy:
        return primary

    sec_fetch = client.fetch_json(NOAA_ENDPOINTS["goes_protons_secondary"], provider="noaa", product="protons")
    secondary = parse_goes_protons_payload(sec_fetch)
    if secondary.product_status != ProductStatus.VALID:
        return primary

    s_ts, s_healthy = _latest_protons_metrics(secondary.records, ref_dt, max_age_seconds)
    if s_healthy and not p_healthy:
        return secondary
    if s_ts is not None and (p_ts is None or s_ts > p_ts):
        return secondary
    return primary
