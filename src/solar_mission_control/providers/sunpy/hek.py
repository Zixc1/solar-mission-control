"""SunPy HEK (Heliophysics Event Knowledgebase) Fido metadata adapter."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

_HEK_CURATED_COLS = (
    "event_starttime",
    "event_peaktime",
    "event_endtime",
    "event_type",
    "obs_instrument",
    "obs_observatory",
    "fl_goescls",
    "fl_peakflux",
    "ar_noaanum",
    "ar_mcintoshcls",
    "ar_mtwilsoncls",
    "hpc_x",
    "hpc_y",
    "hgs_x",
    "hgs_y",
    "frm_name",
    "SOL_standard",
)


def _clean_hek_value(val: Any) -> Any:
    """Convert Astropy/HEK table cell values into plain JSON-safe primitives."""
    if val is None:
        return None
    if getattr(val, "masked", False) or type(val).__name__ == "MaskedConstant":
        return None
    if hasattr(val, "item") and not isinstance(val, (str, bytes)):
        try:
            val = val.item()
        except Exception:
            pass
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return val
    text = str(val).strip()
    if text in ("", "--", "None", "nan", "NaN"):
        return None
    return text


def _extract_hek_rows(results: Any, limit: int = 50) -> List[Dict[str, Any]]:
    """Extract JSON-safe curated rows from a Fido UnifiedResponse or HEKTable."""
    if results is None:
        return []
    table = None
    try:
        table = results["hek"]
    except Exception:
        try:
            if len(results) > 0:
                table = results[0]
        except Exception:
            table = results
    if table is None:
        return []

    colnames = list(getattr(table, "colnames", []) or [])
    if colnames and hasattr(table, "show"):
        keep = [c for c in _HEK_CURATED_COLS if c in colnames]
        if keep:
            try:
                table = table.show(*keep)
                colnames = list(getattr(table, "colnames", []) or keep)
            except Exception:
                pass

    rows: List[Dict[str, Any]] = []
    try:
        iterator = table[:limit]
    except Exception:
        iterator = list(table)[:limit]
    for row in iterator:
        if isinstance(row, dict):
            cleaned = {k: _clean_hek_value(v) for k, v in row.items()}
        elif colnames:
            cleaned = {col: _clean_hek_value(row[col]) for col in colnames}
        else:
            cleaned = dict(row)
        rows.append(cleaned)
    return rows


def query_hek_events(
    start_iso: str,
    end_iso: str,
    event_type: str = "FL",
    *,
    min_peak_flux: Optional[float] = None,
    limit: int = 50,
) -> List[Dict[str, Any]]:
    """Query HEK events via Fido when SunPy net is available; returns empty list offline."""
    try:
        from sunpy.net import Fido, attrs as a  # type: ignore[import-not-found]

        ev_code = str(event_type or "FL").strip().upper()
        if ev_code == "FL" and min_peak_flux is not None:
            query_attr = a.hek.FL & (a.hek.FL.PeakFlux > float(min_peak_flux))
        else:
            query_attr = a.hek.EventType(ev_code)
        res = Fido.search(a.Time(start_iso, end_iso), query_attr)
        return _extract_hek_rows(res, limit=limit)
    except Exception:
        return []


def query_hek_summary(
    start_iso: str,
    end_iso: str,
    *,
    limit: int = 40,
) -> Dict[str, Any]:
    """Query combined HEK flares, active regions, and coronal holes via Fido."""
    rows: List[Dict[str, Any]] = []
    try:
        from sunpy.net import Fido, attrs as a  # type: ignore[import-not-found]

        res = Fido.search(a.Time(start_iso, end_iso), a.hek.FL | a.hek.AR | a.hek.CH)
        rows = _extract_hek_rows(res, limit=limit)
    except Exception:
        rows = query_hek_events(start_iso, end_iso, "FL", limit=limit)

    flares = [r for r in rows if str(r.get("event_type") or "").upper() == "FL"]
    ars = [r for r in rows if str(r.get("event_type") or "").upper() == "AR"]
    chs = [r for r in rows if str(r.get("event_type") or "").upper() == "CH"]
    sample_classes = [str(r["fl_goescls"]) for r in flares[:8] if r.get("fl_goescls")]
    return {
        "available": bool(rows),
        "total": len(rows),
        "flares": flares[:10],
        "active_regions": ars[:10],
        "coronal_holes": chs[:10],
        "counts": {"FL": len(flares), "AR": len(ars), "CH": len(chs)},
        "sample_classes": sample_classes,
    }
