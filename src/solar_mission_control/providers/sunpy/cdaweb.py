"""CDAWeb heliospheric in-situ context adapter (Solar Orbiter MAG via Fido + TimeSeries)."""

from __future__ import annotations

import math
import statistics
import warnings
from pathlib import Path
from typing import Any, Dict, List

from solar_mission_control.providers.sunpy.imagery import _build_fast_parfive_downloader


def summarize_solo_mag_dataframe(df: Any, dataset_id: str = "SOLO_L2_MAG-RTN-NORMAL-1-MINUTE") -> Dict[str, Any]:
    """Compute finite summary statistics from a Solar Orbiter MAG RTN dataframe or row list."""
    rows: List[Dict[str, Any]] = []
    timestamps: List[str] = []

    if df is None:
        return {"available": False, "dataset": dataset_id, "reason": "Empty dataframe"}

    if isinstance(df, list):
        for item in df:
            if isinstance(item, dict):
                rows.append(item)
                timestamps.append(str(item.get("timestamp") or item.get("time") or ""))
    elif hasattr(df, "iterrows") and hasattr(df, "columns"):
        cols = set(df.columns)
        if not {"B_RTN_0", "B_RTN_1", "B_RTN_2"}.issubset(cols):
            return {"available": False, "dataset": dataset_id, "reason": "Missing B_RTN columns"}
        for idx, row in df.iterrows():
            rows.append({
                "B_RTN_0": row["B_RTN_0"],
                "B_RTN_1": row["B_RTN_1"],
                "B_RTN_2": row["B_RTN_2"],
            })
            timestamps.append(idx.isoformat() if hasattr(idx, "isoformat") else str(idx))
    else:
        return {"available": False, "dataset": dataset_id, "reason": "Unsupported dataframe type"}

    valid_bt: List[float] = []
    latest_rtn: List[float] | None = None
    start_utc = ""
    end_utc = ""

    for r, ts in zip(rows, timestamps):
        try:
            b0 = float(r.get("B_RTN_0"))
            b1 = float(r.get("B_RTN_1"))
            b2 = float(r.get("B_RTN_2"))
        except (TypeError, ValueError):
            continue
        if not (math.isfinite(b0) and math.isfinite(b1) and math.isfinite(b2)):
            continue
        bt = math.sqrt(b0 * b0 + b1 * b1 + b2 * b2)
        if not math.isfinite(bt):
            continue
        valid_bt.append(bt)
        latest_rtn = [round(b0, 3), round(b1, 3), round(b2, 3)]
        if not start_utc and ts:
            start_utc = ts
        if ts:
            end_utc = ts

    if not valid_bt:
        return {"available": False, "dataset": dataset_id, "reason": "No finite B_RTN samples"}

    return {
        "available": True,
        "dataset": dataset_id,
        "context_only": True,
        "sample_count": len(valid_bt),
        "start_utc": start_utc or None,
        "end_utc": end_utc or None,
        "latest_b_rtn_nt": latest_rtn,
        "median_bt_nt": round(float(statistics.median(valid_bt)), 2),
        "max_bt_nt": round(float(max(valid_bt)), 2),
    }


def fetch_solo_cdaweb_mag(
    fits_cache_dir: str | Path,
    *,
    lookback_days: int = 14,
    dataset_id: str = "SOLO_L2_MAG-RTN-NORMAL-1-MINUTE",
) -> Dict[str, Any]:
    """Fetch recent Solar Orbiter MAG RTN data from CDAWeb via Fido + SunPy TimeSeries."""
    try:
        from astropy.time import Time  # type: ignore[import-not-found]
        import astropy.units as u  # type: ignore[import-not-found]
        from sunpy.net import Fido, attrs as a  # type: ignore[import-not-found]
        from sunpy.timeseries import TimeSeries  # type: ignore[import-not-found]
    except Exception as exc:
        return {"available": False, "dataset": dataset_id, "reason": f"SunPy/cdflib unavailable ({type(exc).__name__})"}

    try:
        end = Time.now()
        res = Fido.search(a.Time(end - lookback_days * u.day, end), a.cdaweb.Dataset(dataset_id))
        if not res or len(res) == 0 or len(res[0]) == 0:
            return {"available": False, "dataset": dataset_id, "reason": "No CDAWeb files in lookback window"}
        slice_res = res[0, -2:] if len(res[0]) > 2 else res[0]
        dl_dir = Path(fits_cache_dir) / "cdaweb"
        dl_dir.mkdir(parents=True, exist_ok=True)
        dl = _build_fast_parfive_downloader(total_s=25.0, connect_s=10.0)
        fetch_kw: Dict[str, Any] = {"path": str(dl_dir / "{file}"), "progress": False}
        if dl is not None:
            fetch_kw["downloader"] = dl
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", message=".*not the main thread.*", module="parfive.*")
            files = Fido.fetch(slice_res, **fetch_kw)
        if not files:
            return {"available": False, "dataset": dataset_id, "reason": "CDAWeb fetch returned no files"}
        ts = TimeSeries(list(files), concatenate=True)
        df = ts.to_dataframe() if hasattr(ts, "to_dataframe") else None
        return summarize_solo_mag_dataframe(df, dataset_id=dataset_id)
    except Exception as exc:
        return {"available": False, "dataset": dataset_id, "reason": f"{type(exc).__name__}: {exc}"}
