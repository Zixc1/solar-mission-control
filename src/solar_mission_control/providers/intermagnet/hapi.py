"""Public BGS INTERMAGNET HAPI 3.1 1-minute magnetometer client with regional failover."""

from __future__ import annotations

import json
import math
import os
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from solar_mission_control.core.clock import ensure_utc, utcnow
from solar_mission_control.processing.timestamps import parse_utc_timestamp

INTERMAGNET_HAPI_BASE = "https://imag-data.bgs.ac.uk/GIN_V1/hapi"

REGIONAL_MAG_PRIORITY: Tuple[Dict[str, Any], ...] = (
    {"code": "mlt", "name": "Misallat, Egypt", "lat": 29.52, "lon": 30.89, "local_egypt": True},
    {"code": "tam", "name": "Tamanrasset, Algeria", "lat": 22.79, "lon": 5.53, "local_egypt": False},
    {"code": "izn", "name": "Iznik, Turkey", "lat": 40.50, "lon": 29.73, "local_egypt": False},
    {"code": "pag", "name": "Panagjurishte, Bulgaria", "lat": 42.52, "lon": 24.18, "local_egypt": False},
    {"code": "sua", "name": "Surlari, Romania", "lat": 44.68, "lon": 26.25, "local_egypt": False},
    {"code": "ebr", "name": "Ebro, Spain", "lat": 40.82, "lon": 0.49, "local_egypt": False},
    {"code": "hyb", "name": "Hyderabad, India", "lat": 17.41, "lon": 78.55, "local_egypt": False},
)


def parse_hapi_xyz_csv(
    csv_text: str,
    fill_value: float = 99999.0,
) -> Tuple[List[str], List[float], List[float]]:
    """Parse HAPI CSV lines (ISO_UTC,Bx,By,Bz) rejecting non-finite or fill values."""
    timestamps: List[str] = []
    bx_list: List[float] = []
    by_list: List[float] = []
    fill_cutoff = min(99000.0, abs(float(fill_value)) * 0.99)

    for raw_line in (csv_text or "").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or line.lower().startswith("time"):
            continue
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 3:
            continue
        ts = parse_utc_timestamp(parts[0])
        if ts is None:
            continue
        try:
            bx = float(parts[1])
            by = float(parts[2])
        except ValueError:
            continue
        if not (math.isfinite(bx) and math.isfinite(by)):
            continue
        if abs(bx) >= fill_cutoff or abs(by) >= fill_cutoff:
            continue
        timestamps.append(ensure_utc(ts).isoformat())
        bx_list.append(bx)
        by_list.append(by)

    return timestamps, bx_list, by_list


def parse_iaga2002_text(
    iaga_text: str,
    fill_cutoff: float = 88000.0,
) -> Tuple[List[str], List[float], List[float], str]:
    """Parse IAGA-2002 1-minute text (.min) rejecting 99999/88888 fill values."""
    timestamps: List[str] = []
    bx_list: List[float] = []
    by_list: List[float] = []
    station_code = ""
    reported = "XYZF"
    in_data = False

    for raw_line in (iaga_text or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        upper = line.upper()
        if not in_data:
            if upper.startswith("DATE") and "TIME" in upper:
                in_data = True
                continue
            if upper.startswith("IAGA CODE"):
                val = line.split("|", 1)[0][9:].strip().upper()
                if val:
                    station_code = val[:8]
            elif upper.startswith("REPORTED"):
                val = line.split("|", 1)[0][8:].strip().upper()
                if val:
                    reported = val
            continue

        parts = line.split()
        if len(parts) < 6:
            continue
        ts = parse_utc_timestamp(f"{parts[0]}T{parts[1]}Z")
        if ts is None:
            continue
        try:
            c1 = float(parts[3])
            c2 = float(parts[4])
        except ValueError:
            continue
        if not (math.isfinite(c1) and math.isfinite(c2)):
            continue
        if abs(c1) >= fill_cutoff or abs(c2) >= fill_cutoff:
            continue

        if reported.startswith("HD"):
            d_rad = math.radians(c2 / 60.0)
            bx = c1 * math.cos(d_rad)
            by = c1 * math.sin(d_rad)
        else:
            bx = c1
            by = c2

        timestamps.append(ensure_utc(ts).isoformat())
        bx_list.append(bx)
        by_list.append(by)

    return timestamps, bx_list, by_list, station_code


def _load_local_override_csv(csv_path: Path, ref_dt: datetime, max_age_seconds: int) -> Optional[Dict[str, Any]]:
    if not csv_path.is_file():
        return None
    try:
        txt = csv_path.read_text(encoding="utf-8", errors="replace")
        head = txt[:2048].upper()
        is_iaga = (
            csv_path.suffix.lower() in {".min", ".iaga", ".iaga2002"}
            or ("DATE" in head and "TIME" in head and "|" in head)
            or "IAGA CODE" in head
        )
        station_code = "MLT"
        if is_iaga:
            ts_list, bx_list, by_list, parsed_code = parse_iaga2002_text(txt)
            if parsed_code:
                station_code = parsed_code
        else:
            ts_list, bx_list, by_list = parse_hapi_xyz_csv(txt)
        if len(ts_list) < 30:
            return None
        latest_dt = parse_utc_timestamp(ts_list[-1])
        if latest_dt is None:
            return None
        age_s = max(0.0, (ref_dt - ensure_utc(latest_dt)).total_seconds())
        if age_s > float(max_age_seconds):
            return None
        return {
            "available": True,
            "station_code": station_code,
            "station_name": f"{station_code} Egypt (Local NRIAG Feed)",
            "station_lat": 29.52 if station_code == "MLT" else 22.49,
            "station_lon": 30.89 if station_code == "MLT" else 31.55,
            "is_local_egypt": True,
            "latest_timestamp": ts_list[-1],
            "age_seconds": round(age_s, 1),
            "timestamps": ts_list,
            "bx_nt": bx_list,
            "by_nt": by_list,
            "sample_count": len(ts_list),
        }
    except Exception:
        return None


def fetch_regional_magnetometer(
    *,
    hours_back: int = 6,
    max_age_seconds: int = 7200,
    timeout_seconds: float = 10.0,
    reference_time: Optional[datetime] = None,
    network_enabled: bool = True,
) -> Dict[str, Any]:
    """Fetch trailing 1-minute (Bx, By) magnetogram from local override or public INTERMAGNET HAPI."""
    ref_dt = ensure_utc(reference_time) if reference_time is not None else utcnow()

    override_env = (
        os.environ.get("SMC_EGYPT_MAG_FILE", "").strip()
        or os.environ.get("SMC_EGYPT_MAG_CSV", "").strip()
    )
    if override_env:
        local_res = _load_local_override_csv(Path(override_env), ref_dt, max_age_seconds)
        if local_res is not None:
            return local_res

    if not network_enabled:
        return {"available": False, "reason": "Network disabled"}

    headers = {"User-Agent": "solar-mission-control/6.2"}
    t_out = max(4.0, float(timeout_seconds))
    last_reason = "No fresh INTERMAGNET regional station available"

    for st in REGIONAL_MAG_PRIORITY:
        code = st["code"]
        info_url = f"{INTERMAGNET_HAPI_BASE}/info?dataset={code}/best-avail/PT1M/xyzf"
        try:
            req_info = urllib.request.Request(info_url, headers=headers)
            with urllib.request.urlopen(req_info, timeout=t_out) as resp:
                info = json.loads(resp.read().decode("utf-8", "replace"))
            stop_raw = info.get("stopDate")
            stop_dt = parse_utc_timestamp(stop_raw)
            if stop_dt is None:
                continue
            stop_dt = ensure_utc(stop_dt)
            age_s = max(0.0, (ref_dt - stop_dt).total_seconds())
            if age_s > float(max_age_seconds):
                last_reason = f"{code.upper()} stale ({age_s / 3600.0:.1f}h old)"
                continue

            clamped_stop = min(ref_dt, stop_dt)
            start_dt = clamped_stop - timedelta(hours=max(1, int(hours_back)))
            data_url = (
                f"{INTERMAGNET_HAPI_BASE}/data?dataset={code}/best-avail/PT1M/xyzf"
                f"&parameters=Field_Vector"
                f"&start={start_dt.strftime('%Y-%m-%dT%H:%M:%SZ')}"
                f"&stop={clamped_stop.strftime('%Y-%m-%dT%H:%M:%SZ')}"
            )
            req_data = urllib.request.Request(data_url, headers=headers)
            with urllib.request.urlopen(req_data, timeout=t_out) as resp_d:
                csv_text = resp_d.read().decode("utf-8", "replace")

            ts_list, bx_list, by_list = parse_hapi_xyz_csv(csv_text)
            if len(ts_list) < 30:
                last_reason = f"{code.upper()} insufficient finite samples ({len(ts_list)})"
                continue

            latest_dt = parse_utc_timestamp(ts_list[-1]) or clamped_stop
            obs_age = max(0.0, (ref_dt - ensure_utc(latest_dt)).total_seconds())
            return {
                "available": True,
                "station_code": code.upper(),
                "station_name": st["name"],
                "station_lat": st["lat"],
                "station_lon": st["lon"],
                "is_local_egypt": bool(st["local_egypt"]),
                "latest_timestamp": ts_list[-1],
                "age_seconds": round(obs_age, 1),
                "timestamps": ts_list,
                "bx_nt": bx_list,
                "by_nt": by_list,
                "sample_count": len(ts_list),
            }
        except Exception as exc:
            last_reason = f"{code.upper()}: {type(exc).__name__}"
            continue

    return {"available": False, "reason": last_reason}
