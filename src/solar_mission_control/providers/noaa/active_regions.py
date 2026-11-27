"""NOAA SWPC solar active regions adapter."""

from __future__ import annotations

from typing import Any, Dict, List

from solar_mission_control.domain.enums import ProductStatus
from solar_mission_control.processing.finite_numbers import as_int, as_optional_float
from solar_mission_control.processing.normalization import get_key
from solar_mission_control.providers.noaa.endpoints import NOAA_ENDPOINTS
from solar_mission_control.providers.noaa.schemas import validate_swpc_list
from solar_mission_control.providers.product_result import ProductResult
from solar_mission_control.transport.client import TransportClient
from solar_mission_control.transport.fetch_result import FetchResult


def magnetic_complexity_flag(mag_class: str) -> str:
    """Classify NOAA Mount Wilson magnetic complexity string."""
    value = (mag_class or "").upper().replace(" ", "")
    if "D" in value or "DELTA" in value:
        return "HIGH (delta-bearing)"
    if "G" in value or "GAMMA" in value:
        return "ELEVATED (gamma)"
    if "B" in value or "BETA" in value:
        return "MODERATE (beta)"
    if "A" in value or "ALPHA" in value:
        return "LOW (alpha)"
    return "UNKNOWN"


def parse_active_regions_payload(fetch: FetchResult) -> ProductResult[List[Dict[str, Any]]]:
    if not fetch.ok:
        return ProductResult.from_transport_failure("noaa", "active_regions", fetch, [])
    ok_schema, rows, err = validate_swpc_list(fetch.data, ("region", "observed_date"))
    if not ok_schema:
        return ProductResult(
            provider="noaa",
            product="active_regions",
            transport_status=fetch.status,
            product_status=ProductStatus.INVALID_SCHEMA,
            records=[],
            retrieved_at=fetch.retrieved_at,
            payload_hash=fetch.payload_hash,
            error=err,
        )
    latest_date = max((str(get_key(r, "observed_date", default="")) for r in rows), default="")
    by_region: Dict[int, Dict[str, Any]] = {}
    for r in rows:
        obs_date = str(get_key(r, "observed_date", default=""))
        if latest_date and obs_date != latest_date:
            continue
        reg = as_int(get_key(r, "region"))
        if reg is None or reg < 0:
            continue
        mag_cls = str(get_key(r, "mag_class", default=""))
        by_region[reg] = {
            "region": reg,
            "observed_date": obs_date,
            "location": str(get_key(r, "location", default="")),
            "area": as_optional_float(get_key(r, "area")),
            "spots": as_int(get_key(r, "number_spots")),
            "mag_class": mag_cls,
            "spot_class": str(get_key(r, "spot_class", default="")),
            "complexity": magnetic_complexity_flag(mag_cls),
            "c_flare_probability": as_optional_float(get_key(r, "c_flare_probability")),
            "m_flare_probability": as_optional_float(get_key(r, "m_flare_probability")),
            "x_flare_probability": as_optional_float(get_key(r, "x_flare_probability")),
            "proton_probability": as_optional_float(get_key(r, "proton_probability")),
        }
    records = sorted(
        by_region.values(),
        key=lambda r: (
            -(r.get("m_flare_probability") or 0.0),
            -(r.get("x_flare_probability") or 0.0),
            -(r.get("area") or 0.0),
            int(r.get("region") or 0),
        ),
    )
    return ProductResult(
        provider="noaa",
        product="active_regions",
        transport_status=fetch.status,
        product_status=ProductStatus.VALID if records else ProductStatus.EMPTY,
        records=records,
        retrieved_at=fetch.retrieved_at,
        provider_issued_at=fetch.provider_issued_at,
        payload_hash=fetch.payload_hash,
        valid_count=len(records),
    )


def fetch_active_regions(client: TransportClient, url: str | None = None) -> ProductResult[List[Dict[str, Any]]]:
    fetch = client.fetch_json(url or NOAA_ENDPOINTS["active_regions"], provider="noaa", product="active_regions")
    return parse_active_regions_payload(fetch)
