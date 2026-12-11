"""NOAA SWPC GOES >=2 MeV integral electron flux adapter (context-only GEO charging watch)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple

from solar_mission_control.core.clock import ensure_utc, utcnow
from solar_mission_control.domain.enums import ProductStatus
from solar_mission_control.processing.finite_numbers import MISSING, as_float, is_finite_number
from solar_mission_control.processing.timestamps import parse_utc_timestamp
from solar_mission_control.providers.noaa.endpoints import NOAA_ENDPOINTS
from solar_mission_control.providers.noaa.schemas import validate_swpc_list
from solar_mission_control.providers.product_result import ProductResult
from solar_mission_control.transport.client import TransportClient
from solar_mission_control.transport.fetch_result import FetchResult


def parse_goes_electrons_payload(fetch: FetchResult) -> ProductResult[List[Dict[str, Any]]]:
    """Parse GOES >=2 MeV integral electron records without coercing missing flux to 0.0."""
    if not fetch.ok:
        return ProductResult.from_transport_failure("noaa", "electrons", fetch, [])
    ok_schema, rows, err = validate_swpc_list(fetch.data, ("time_tag",))
    if not ok_schema:
        return ProductResult(
            provider="noaa",
            product="electrons",
            transport_status=fetch.status,
            product_status=ProductStatus.INVALID_SCHEMA,
            records=[],
            retrieved_at=fetch.retrieved_at,
            provider_issued_at=fetch.provider_issued_at,
            payload_hash=fetch.payload_hash,
            error=err,
        )

    records: List[Dict[str, Any]] = []
    invalid = 0
    for item in rows:
        ts = parse_utc_timestamp(item.get("time_tag"))
        if ts is None:
            invalid += 1
            continue
        flux = as_float(item.get("flux"), MISSING)
        if not is_finite_number(flux) or float(flux) < 0.0:
            invalid += 1
            continue
        energy = str(item.get("energy") or "").replace(" ", "").lower()
        if energy and "2mev" not in energy:
            continue
        sat = str(item.get("satellite") or "GOES")
        records.append({
            "timestamp": ensure_utc(ts).isoformat(),
            "flux_2mev": float(flux),
            "satellite": sat,
            "energy": ">=2 MeV",
        })

    records.sort(key=lambda r: r["timestamp"])
    status = ProductStatus.VALID if records else ProductStatus.EMPTY
    return ProductResult(
        provider="noaa",
        product="electrons",
        transport_status=fetch.status,
        product_status=status,
        records=records,
        retrieved_at=fetch.retrieved_at,
        provider_issued_at=fetch.provider_issued_at,
        payload_hash=fetch.payload_hash,
        valid_count=len(records),
        invalid_count=invalid,
    )


def _latest_electrons_metrics(
    records: Sequence[Dict[str, Any]],
    ref_dt: datetime,
    max_age_seconds: int = 3600,
) -> Tuple[Optional[datetime], bool]:
    valid: List[Tuple[datetime, float]] = []
    for r in records:
        ts = parse_utc_timestamp(r.get("timestamp"))
        fl = r.get("flux_2mev")
        if ts is not None and is_finite_number(fl) and float(fl) >= 0.0:
            valid.append((ensure_utc(ts), float(fl)))
    if not valid:
        return None, False
    latest_ts = max(ts for ts, _ in valid)
    age_s = (ref_dt - latest_ts).total_seconds()
    return latest_ts, age_s <= max_age_seconds


def fetch_goes_electrons(
    client: TransportClient,
    url: str | None = None,
    *,
    max_age_seconds: int = 3600,
    reference_time: Optional[datetime] = None,
) -> ProductResult[List[Dict[str, Any]]]:
    """Fetch GOES >=2 MeV integral electrons with automatic Primary -> Secondary failover."""
    fetch = client.fetch_json(url or NOAA_ENDPOINTS["goes_electrons"], provider="noaa", product="electrons")
    primary = parse_goes_electrons_payload(fetch)
    if url is not None:
        return primary

    ref_dt = ensure_utc(reference_time) if reference_time is not None else utcnow()
    p_ts, p_healthy = _latest_electrons_metrics(primary.records, ref_dt, max_age_seconds)
    if primary.product_status == ProductStatus.VALID and p_healthy:
        return primary

    sec_fetch = client.fetch_json(NOAA_ENDPOINTS["goes_electrons_secondary"], provider="noaa", product="electrons")
    secondary = parse_goes_electrons_payload(sec_fetch)
    if secondary.product_status != ProductStatus.VALID:
        return primary

    s_ts, s_healthy = _latest_electrons_metrics(secondary.records, ref_dt, max_age_seconds)
    if s_healthy and not p_healthy:
        return secondary
    if s_ts is not None and (p_ts is None or s_ts > p_ts):
        return secondary
    return primary
