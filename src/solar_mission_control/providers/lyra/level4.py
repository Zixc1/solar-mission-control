"""PROBA2/LYRA Level 4 irradiance science-context adapter (context-only)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from solar_mission_control.core.clock import utcnow
from solar_mission_control.domain.enums import ProductStatus
from solar_mission_control.processing.timestamps import parse_utc_timestamp
from solar_mission_control.providers.product_result import ProductResult
from solar_mission_control.transport.client import TransportClient

LYRA_URL = "https://proba2.sidc.be/lyra/data/bsd/latest.json"
LYRA_LEVEL4_BASE_URLS = (
    "https://proba2.sidc.be/lyra/data/Level4calibrated",
    "http://proba2.sidc.be/lyra/data/Level4calibrated",
)


def fetch_lyra_level4(client: TransportClient, url: str = LYRA_URL) -> ProductResult[List[Dict[str, Any]]]:
    fetch = client.fetch_json(url, provider="lyra", product="lyra_level4")
    if not fetch.ok:
        return ProductResult.from_transport_failure("lyra", "lyra_level4", fetch, [])
    rows = fetch.data if isinstance(fetch.data, list) else []
    return ProductResult(
        provider="lyra",
        product="lyra_level4",
        transport_status=fetch.status,
        product_status=ProductStatus.VALID if rows else ProductStatus.EMPTY,
        records=rows,
        retrieved_at=fetch.retrieved_at,
        provider_issued_at=fetch.provider_issued_at,
        payload_hash=fetch.payload_hash,
        valid_count=len(rows),
    )


def fetch_lyra_level4_png(
    output_dir: str | Path,
    *,
    day: Optional[datetime] = None,
    timeout_seconds: int = 20,
    network_enabled: bool = True,
) -> Optional[Dict[str, Any]]:
    """Fetch PROBA2/LYRA calibrated Level 4 daily context PNG matching v5.8."""
    if not network_enabled:
        return None
    try:
        import requests
    except ImportError:
        return None

    candidates = []
    if day is None:
        candidates.append(("latest", "LyraL4Clatest.png"))
        today = utcnow()
        for offset in range(0, 5):
            stamp = (today - timedelta(days=offset)).strftime("%Y%m%d")
            candidates.append((stamp, f"LyraL4C{stamp}.png"))
    else:
        stamp = day.astimezone(timezone.utc).strftime("%Y%m%d")
        candidates.append((stamp, f"LyraL4C{stamp}.png"))

    png_sig = b"\x89PNG\r\n\x1a\n"
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for label, filename in candidates:
        for base in LYRA_LEVEL4_BASE_URLS:
            url = f"{base}/{filename}"
            try:
                resp = requests.get(url, timeout=timeout_seconds, allow_redirects=True)
                if resp.status_code == 404 or resp.status_code >= 400:
                    continue
                payload = resp.content
            except Exception:
                continue
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if payload.startswith(png_sig) and len(payload) >= 4096 and (not ctype or "png" in ctype or "octet-stream" in ctype):
                if label == "latest":
                    obs_iso = utcnow().isoformat()
                else:
                    try:
                        obs_iso = datetime.strptime(label, "%Y%m%d").replace(tzinfo=timezone.utc).isoformat()
                    except ValueError:
                        obs_iso = None
                dest = out_dir / "proba2_lyra_l4.png"
                dest.write_bytes(payload)
                return {
                    "available": True,
                    "key": "proba2_lyra_l4",
                    "title": "PROBA2/LYRA Level 4 Calibrated Irradiance",
                    "caption": (
                        "One-minute calibrated irradiance for LYRA channels 1-4: Lyman-alpha, Herzberg, "
                        "Aluminium, and Zirconium. Context product only; eclipse/spacecraft artefacts may remain."
                    ),
                    "category": "lyra",
                    "source": "PROBA2 Science Center LYRA",
                    "url": str(resp.url),
                    "filename": filename,
                    "observation_time_utc": obs_iso,
                    "staged_path": str(dest),
                    "bytes": len(payload),
                }
    return None


def filter_lyra_rows_with_lytaf(
    rows: Sequence[Dict[str, Any]],
    lytaf_events: Sequence[Dict[str, Any]],
    *,
    timestamp_key: str = "timestamp",
) -> Tuple[List[Dict[str, Any]], int]:
    """Drop LYRA rows falling inside any LYTAF [begin_time, end_time] artifact interval."""
    intervals: List[Tuple[datetime, datetime]] = []
    for ev in lytaf_events:
        if not isinstance(ev, dict):
            continue
        t_start = parse_utc_timestamp(ev.get("begin_time"))
        t_end = parse_utc_timestamp(ev.get("end_time"))
        if t_start is not None and t_end is not None and t_end >= t_start:
            intervals.append((t_start, t_end))

    if not intervals:
        return [dict(r) for r in rows if isinstance(r, dict)], 0

    kept: List[Dict[str, Any]] = []
    removed = 0
    for row in rows:
        if not isinstance(row, dict):
            continue
        dt = parse_utc_timestamp(row.get(timestamp_key))
        if dt is not None and any(t0 <= dt <= t1 for t0, t1 in intervals):
            removed += 1
        else:
            kept.append(dict(row))
    return kept, removed


def fetch_lyra_lytaf_summary(start_time: datetime, end_time: datetime) -> Dict[str, Any]:
    """Query PROBA2/LYRA LYTAF artifact database via sunkit_instruments.lyra."""
    try:
        from sunkit_instruments import lyra as sunkit_lyra  # type: ignore[import-not-found]
    except Exception as exc:
        return {
            "available": False,
            "reason": f"sunkit_instruments not installed ({type(exc).__name__})",
            "event_count": 0,
        }

    start_str = start_time.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    end_str = end_time.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    try:
        events = sunkit_lyra.get_lytaf_events(start_str, end_str)
    except Exception as exc:
        return {
            "available": False,
            "reason": f"{type(exc).__name__}: {exc}",
            "event_count": 0,
        }

    event_types: Dict[str, int] = {}
    sample_events: List[Dict[str, Any]] = []
    count = 0
    for ev in events:
        count += 1
        try:
            ev_type = str(ev["event_type"]) if "event_type" in getattr(ev, "dtype", ()).names else str(getattr(ev, "event_type", "Unknown"))
        except Exception:
            ev_type = "Unknown"
        event_types[ev_type] = event_types.get(ev_type, 0) + 1
        if len(sample_events) < 5:
            def _field(name: str) -> Any:
                try:
                    return ev[name]
                except Exception:
                    return getattr(ev, name, None)
            b_dt = parse_utc_timestamp(_field("begin_time"))
            e_dt = parse_utc_timestamp(_field("end_time"))
            sample_events.append({
                "begin_time": b_dt.isoformat() if b_dt else str(_field("begin_time") or ""),
                "end_time": e_dt.isoformat() if e_dt else str(_field("end_time") or ""),
                "event_type": ev_type,
                "description": str(_field("event_type_description") or _field("description") or "").strip(),
            })

    return {
        "available": True,
        "source": "sunkit_instruments.lyra / LYTAF",
        "event_count": count,
        "event_types": event_types,
        "sample_events": sample_events,
    }


def remove_lytaf_from_timeseries(lyra_ts: Any, *, return_artifacts: bool = False) -> Any:
    """Filter LYTAF artifacts from a SunPy LYRATimeSeries via sunkit_instruments.lyra."""
    from sunkit_instruments import lyra as sunkit_lyra  # type: ignore[import-not-found]

    return sunkit_lyra.remove_lytaf_events_from_timeseries(lyra_ts, return_artifacts=return_artifacts)
