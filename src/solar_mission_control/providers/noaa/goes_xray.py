"""NOAA SWPC GOES X-ray adapter (preserves NaN for missing short/long channels)."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple

from solar_mission_control.core.clock import ensure_utc, utcnow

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


def _latest_xray_metrics(
    records: Sequence[XRayData],
    ref_dt: datetime,
    max_age_seconds: int = 3600,
) -> Tuple[Optional[datetime], Optional[float], bool]:
    """Return (latest_positive_ts, latest_positive_flux, is_healthy) for GOES X-ray records."""
    pos = [r for r in records if is_finite_number(r.flux_long) and float(r.flux_long) > 0.0]
    if not pos:
        return None, None, False
    latest = max(pos, key=lambda r: r.timestamp)
    age_s = (ref_dt - ensure_utc(latest.timestamp)).total_seconds()
    return latest.timestamp, float(latest.flux_long), age_s <= max_age_seconds


def fetch_goes_xray(
    client: TransportClient,
    url: str | None = None,
    *,
    max_age_seconds: int = 3600,
    reference_time: Optional[datetime] = None,
) -> ProductResult[List[XRayData]]:
    fetch = client.fetch_json(url or NOAA_ENDPOINTS["goes_xray"], provider="noaa", product="xray")
    primary = parse_goes_xray_payload(fetch)
    if url is not None:
        return primary

    ref_dt = ensure_utc(reference_time) if reference_time is not None else utcnow()
    p_ts, p_flux, p_healthy = _latest_xray_metrics(primary.records, ref_dt, max_age_seconds)
    if primary.product_status == ProductStatus.VALID and p_healthy:
        return primary

    sec_fetch = client.fetch_json(NOAA_ENDPOINTS["goes_xray_secondary"], provider="noaa", product="xray")
    secondary = parse_goes_xray_payload(sec_fetch)
    if secondary.product_status != ProductStatus.VALID:
        return primary

    s_ts, s_flux, s_healthy = _latest_xray_metrics(secondary.records, ref_dt, max_age_seconds)
    if s_healthy and not p_healthy:
        return secondary
    if s_flux is not None and p_flux is None:
        return secondary
    if s_ts is not None and p_ts is not None and s_ts > p_ts:
        return secondary
    return primary
