"""NOAA SWPC Real-Time Solar Wind (RTSW) L1 fleet adapter."""

from __future__ import annotations

from datetime import datetime
from typing import Dict, List, Tuple

from solar_mission_control.domain.enums import ProductStatus
from solar_mission_control.domain.telemetry import SolarWindData
from solar_mission_control.processing.finite_numbers import MISSING, as_bool, as_float, is_finite_number
from solar_mission_control.processing.normalization import get_key, normalize_l1_source_name
from solar_mission_control.processing.timestamps import parse_utc_timestamp
from solar_mission_control.providers.noaa.endpoints import NOAA_ENDPOINTS
from solar_mission_control.providers.noaa.schemas import validate_swpc_list
from solar_mission_control.providers.product_result import ProductResult
from solar_mission_control.transport.client import TransportClient
from solar_mission_control.transport.fetch_result import FetchResult


def _assign_channel(rec: Dict[str, object], key: str, value: float) -> None:
    """Write a channel value without letting a NaN/missing row clobber a finite reading."""
    if is_finite_number(value) or key not in rec:
        rec[key] = value


def parse_rtsw_payloads(plasma_fetch: FetchResult, mag_fetch: FetchResult) -> ProductResult[List[SolarWindData]]:
    """Combine RTSW plasma and magnetic field feeds per (1-minute bin, source) preserving NaNs."""
    if not plasma_fetch.ok and not mag_fetch.ok:
        return ProductResult.from_transport_failure("noaa", "solar_wind", plasma_fetch, [])

    plasma_rows: List[Dict] = []
    mag_rows: List[Dict] = []
    warnings: List[str] = []

    if plasma_fetch.ok:
        ok_p, plasma_rows, err_p = validate_swpc_list(plasma_fetch.data, ("time_tag",))
        if not ok_p:
            return ProductResult(
                provider="noaa",
                product="solar_wind",
                transport_status=plasma_fetch.status,
                product_status=ProductStatus.INVALID_SCHEMA,
                records=[],
                retrieved_at=plasma_fetch.retrieved_at,
                provider_issued_at=plasma_fetch.provider_issued_at,
                payload_hash=plasma_fetch.payload_hash,
                error=f"plasma schema error: {err_p}",
            )
    else:
        warnings.append(f"plasma unavailable: {plasma_fetch.error}")

    if mag_fetch.ok:
        ok_m, mag_rows, err_m = validate_swpc_list(mag_fetch.data, ("time_tag",))
        if not ok_m:
            warnings.append(f"mag schema error: {err_m}")
            mag_rows = []
    else:
        warnings.append(f"mag unavailable: {mag_fetch.error}")

    merged: Dict[Tuple[datetime, str], Dict[str, object]] = {}
    invalid = 0

    for row in plasma_rows:
        ts = parse_utc_timestamp(get_key(row, "time_tag"))
        if ts is None:
            invalid += 1
            continue
        src = normalize_l1_source_name(str(get_key(row, "source", default="UNKNOWN")))
        bin_ts = ts.replace(second=0, microsecond=0)
        rec = merged.setdefault((bin_ts, src), {"active": False, "timestamp": ts})
        if ts > rec["timestamp"]:  # type: ignore[operator]
            rec["timestamp"] = ts
        _assign_channel(rec, "speed", as_float(get_key(row, "proton_speed", "speed"), MISSING))
        _assign_channel(rec, "density", as_float(get_key(row, "proton_density", "density"), MISSING))
        _assign_channel(rec, "temperature", as_float(get_key(row, "proton_temperature", "temperature"), MISSING))
        rec["active"] = bool(rec["active"]) or as_bool(get_key(row, "active", default=False))

    for row in mag_rows:
        ts = parse_utc_timestamp(get_key(row, "time_tag"))
        if ts is None:
            invalid += 1
            continue
        src = normalize_l1_source_name(str(get_key(row, "source", default="UNKNOWN")))
        bin_ts = ts.replace(second=0, microsecond=0)
        rec = merged.setdefault((bin_ts, src), {"active": False, "timestamp": ts})
        if ts > rec["timestamp"]:  # type: ignore[operator]
            rec["timestamp"] = ts
        _assign_channel(rec, "bx", as_float(get_key(row, "bx_gsm", "bx"), MISSING))
        _assign_channel(rec, "bz", as_float(get_key(row, "bz_gsm", "bz"), MISSING))
        _assign_channel(rec, "by", as_float(get_key(row, "by_gsm", "by"), MISSING))
        _assign_channel(rec, "bt", as_float(get_key(row, "bt"), MISSING))
        rec["active"] = bool(rec["active"]) or as_bool(get_key(row, "active", default=False))

    records: List[SolarWindData] = []
    for (_bin_ts, src), rec in sorted(merged.items(), key=lambda pair: (pair[0][0], pair[0][1])):
        ts = rec["timestamp"]  # type: ignore[assignment]
        speed = float(rec.get("speed", MISSING))
        density = float(rec.get("density", MISSING))
        temp = float(rec.get("temperature", MISSING))
        bx = float(rec.get("bx", MISSING))
        bz = float(rec.get("bz", MISSING))
        by = float(rec.get("by", MISSING))
        bt = float(rec.get("bt", MISSING))
        if not any(is_finite_number(v) for v in (speed, density, bz, bt)):
            invalid += 1
            continue
        records.append(
            SolarWindData(
                timestamp=ts,
                speed=speed,
                density=density,
                temperature=temp,
                bz=bz,
                by=by,
                bt=bt,
                bx=bx,
                source=src,
                active=bool(rec.get("active", False)),
                retrieved_at=plasma_fetch.retrieved_at or mag_fetch.retrieved_at,
                provider_issued_at=plasma_fetch.provider_issued_at or mag_fetch.provider_issued_at,
                payload_hash=plasma_fetch.payload_hash or mag_fetch.payload_hash,
            )
        )
    records.sort(key=lambda r: (r.timestamp, r.source))

    status = ProductStatus.VALID if (records and not warnings) else (ProductStatus.DEGRADED if records else ProductStatus.EMPTY)
    return ProductResult(
        provider="noaa",
        product="solar_wind",
        transport_status=plasma_fetch.status if plasma_fetch.ok else mag_fetch.status,
        product_status=status,
        records=records,
        retrieved_at=plasma_fetch.retrieved_at or mag_fetch.retrieved_at,
        provider_issued_at=plasma_fetch.provider_issued_at or mag_fetch.provider_issued_at,
        payload_hash=plasma_fetch.payload_hash or mag_fetch.payload_hash,
        valid_count=len(records),
        invalid_count=invalid,
        warnings=warnings,
    )


def fetch_rtsw(
    client: TransportClient,
    plasma_url: str | None = None,
    mag_url: str | None = None,
) -> ProductResult[List[SolarWindData]]:
    p = client.fetch_json(plasma_url or NOAA_ENDPOINTS["rtsw_plasma"], provider="noaa", product="rtsw_plasma")
    m = client.fetch_json(mag_url or NOAA_ENDPOINTS["rtsw_mag"], provider="noaa", product="rtsw_mag")
    return parse_rtsw_payloads(p, m)
