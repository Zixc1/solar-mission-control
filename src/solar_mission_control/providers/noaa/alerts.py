"""NOAA SWPC operational alerts and bulletins adapter."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence

from solar_mission_control.core.clock import ensure_utc, utcnow
from solar_mission_control.domain.enums import ProductStatus
from solar_mission_control.processing.normalization import get_key
from solar_mission_control.processing.timestamps import parse_utc_timestamp
from solar_mission_control.providers.noaa.endpoints import NOAA_ENDPOINTS
from solar_mission_control.providers.noaa.schemas import validate_swpc_list
from solar_mission_control.providers.product_result import ProductResult
from solar_mission_control.transport.client import TransportClient
from solar_mission_control.transport.fetch_result import FetchResult


def _classify_alert_severity(message: str) -> str:
    upper = (message or "").upper()
    if any(tok in upper for tok in ("EXTREME", "X10", "G5", "S5", "R5")):
        return "EXTREME"
    if any(tok in upper for tok in ("SEVERE", "G4", "S4", "R4", "X1", "X2", "X3", "X4", "X5")):
        return "MAJOR"
    if any(tok in upper for tok in ("MODERATE", "G2", "G3", "S2", "S3", "R2", "R3", "M5")):
        return "MODERATE"
    return "MINOR"


def _classify_alert_type(message: str) -> str:
    upper = (message or "").upper()
    if any(tok in upper for tok in ("TYPE II", "TYPE III", "ALTTP2", "ALTTP3", "RADIO")):
        return "Radio Burst"
    if any(tok in upper for tok in ("FLR", "X-RAY", "FLARE")):
        return "Solar Flare"
    if "CME" in upper:
        return "CME"
    if any(tok in upper for tok in ("GEOMAG", "KP", "K0")):
        return "Geomagnetic"
    if "PROTON" in upper:
        return "Proton Event"
    return "General"


_SWPC_VALID_TO_RE = re.compile(
    r"(?:Valid\s+To|Now\s+Valid\s+Until)\s*:\s*(\d{4}\s+[A-Za-z]{3}\s+\d{1,2}\s+\d{4})\s*UTC",
    re.IGNORECASE,
)


def _extract_swpc_valid_to(message: str) -> Optional[datetime]:
    """Parse embedded NOAA SWPC bulletin expiration timestamps like 'Valid To: 2026 Dec 04 0900 UTC'."""
    match = _SWPC_VALID_TO_RE.search(message or "")
    if not match:
        return None
    try:
        return datetime.strptime(" ".join(match.group(1).split()), "%Y %b %d %H%M").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def extract_radio_burst_triggers(
    alerts: Sequence[Dict[str, Any]],
    *,
    reference_time: Optional[datetime] = None,
    window_hours: float = 24.0,
) -> Dict[str, Any]:
    """Extract Type-II (CME shock) and Type-III (SEP electron-beam early warning) radio burst flags."""
    now = ensure_utc(reference_time) if reference_time is not None else utcnow()
    cutoff = now - timedelta(hours=max(1.0, float(window_hours)))
    type_ii_count = 0
    type_iii_count = 0
    latest_ii: Optional[datetime] = None
    latest_iii: Optional[datetime] = None

    for item in alerts or ():
        if not isinstance(item, dict):
            continue
        text = str(item.get("message") or item.get("product_text") or "")
        pid = str(item.get("product_id") or "").upper()
        upper = text.upper()
        issued = parse_utc_timestamp(item.get("issue_datetime") or item.get("issue_time") or item.get("time_tag"))
        if issued is not None and (issued < cutoff or issued > now + timedelta(minutes=15)):
            continue
        is_ii = bool(re.search(r"\bTYPE\s+II\b", upper)) or ("ALTTP2" in pid) or ("ALTTP2" in upper)
        is_iii = bool(re.search(r"\bTYPE\s+III\b", upper)) or ("ALTTP3" in pid) or ("ALTTP3" in upper)
        if is_ii:
            type_ii_count += 1
            if issued is not None and (latest_ii is None or issued > latest_ii):
                latest_ii = issued
        if is_iii:
            type_iii_count += 1
            if issued is not None and (latest_iii is None or issued > latest_iii):
                latest_iii = issued

    return {
        "type_ii_active": type_ii_count > 0,
        "type_iii_active": type_iii_count > 0,
        "type_ii_count": type_ii_count,
        "type_iii_count": type_iii_count,
        "latest_type_ii_utc": latest_ii.isoformat() if latest_ii else None,
        "latest_type_iii_utc": latest_iii.isoformat() if latest_iii else None,
    }


def classify_swpc_alerts(
    alerts: Sequence[Dict[str, Any]],
    *,
    reference_time: Optional[datetime] = None,
    max_passed_hours: float = 10.0,
) -> Dict[str, Any]:
    """Classify SWPC alerts into active (non-expired within 10h), recent 72h, and historical groups."""
    now = ensure_utc(reference_time) if reference_time is not None else utcnow()
    active_cutoff = now - timedelta(hours=max(0.0, float(max_passed_hours)))
    recent_cutoff = now - timedelta(hours=72)
    active: List[Dict[str, Any]] = []
    recent_72h: List[Dict[str, Any]] = []
    historical: List[Dict[str, Any]] = []
    by_severity = {"EXTREME": 0, "MAJOR": 0, "MODERATE": 0, "MINOR": 0}

    for item in alerts or ():
        if not isinstance(item, dict):
            continue
        text = str(item.get("message") or item.get("product_text") or "")
        issued = parse_utc_timestamp(item.get("issue_datetime") or item.get("issue_time") or item.get("time_tag"))
        upper = text.upper()
        cancelled = any(tok in upper for tok in ("CANCEL WATCH", "CANCEL WARNING", "CANCEL ALERT"))
        summary = ("SUMMARY:" in upper) or ("SPACE WEATHER MESSAGE CODE: SUMP" in upper)
        explicit_end = parse_utc_timestamp(item.get("valid_to") or item.get("expiration_time") or item.get("end_time")) or _extract_swpc_valid_to(text)
        valid_window = (
            explicit_end >= now
            if explicit_end is not None
            else (issued is not None and active_cutoff <= issued <= now)
        )
        sev = _classify_alert_severity(text)
        enriched = {
            "product_id": str(item.get("product_id") or ""),
            "issue_datetime": item.get("issue_datetime") or (issued.isoformat() if issued else "Unknown"),
            "valid_to": explicit_end.isoformat() if explicit_end else None,
            "severity": sev,
            "alert_type": _classify_alert_type(text),
            "message": text,
        }
        if not cancelled and not summary and valid_window:
            active.append(enriched)
            by_severity[sev] = by_severity.get(sev, 0) + 1
        elif issued is not None and issued >= recent_cutoff:
            recent_72h.append(enriched)
        else:
            historical.append(enriched)

    return {
        "active": active,
        "recent_72h": recent_72h,
        "historical": historical,
        "active_count": len(active),
        "recent_72h_count": len(recent_72h),
        "by_severity": by_severity,
        "radio_bursts": extract_radio_burst_triggers(alerts, reference_time=now),
    }


def parse_swpc_alerts_payload(fetch: FetchResult) -> ProductResult[List[Dict[str, Any]]]:
    if not fetch.ok:
        return ProductResult.from_transport_failure("noaa", "swpc_alerts", fetch, [])
    ok_schema, rows, err = validate_swpc_list(fetch.data, ("product_id", "message"))
    if not ok_schema:
        return ProductResult(
            provider="noaa",
            product="swpc_alerts",
            transport_status=fetch.status,
            product_status=ProductStatus.INVALID_SCHEMA,
            records=[],
            retrieved_at=fetch.retrieved_at,
            payload_hash=fetch.payload_hash,
            error=err,
        )
    records = [
        {
            "product_id": str(get_key(r, "product_id", default="")),
            "issue_datetime": get_key(r, "issue_datetime"),
            "message": str(get_key(r, "message", default="")),
        }
        for r in rows
    ]
    return ProductResult(
        provider="noaa",
        product="swpc_alerts",
        transport_status=fetch.status,
        product_status=ProductStatus.VALID if records else ProductStatus.EMPTY,
        records=records,
        retrieved_at=fetch.retrieved_at,
        provider_issued_at=fetch.provider_issued_at,
        payload_hash=fetch.payload_hash,
        valid_count=len(records),
    )


def fetch_swpc_alerts(client: TransportClient, url: str | None = None) -> ProductResult[List[Dict[str, Any]]]:
    fetch = client.fetch_json(url or NOAA_ENDPOINTS["alerts"], provider="noaa", product="swpc_alerts")
    return parse_swpc_alerts_payload(fetch)
