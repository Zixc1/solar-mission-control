"""SunPy record selection and optional local Map/TimeSeries science-context loader."""

from __future__ import annotations

from dataclasses import dataclass
import importlib.util
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

try:
    import sunpy.map as sunpy_map  # type: ignore[import-not-found]
    HAS_SUNPY_MAP = True
except (ImportError, AttributeError, OSError):
    sunpy_map = None
    HAS_SUNPY_MAP = False

sunpy_ts = None
try:
    HAS_SUNPY_TIMESERIES = importlib.util.find_spec("sunpy.timeseries") is not None
except (ImportError, AttributeError, ValueError):
    HAS_SUNPY_TIMESERIES = False

MAX_SUNPY_CONTEXT_PRODUCTS = 12


@dataclass(frozen=True)
class SunPyContextItem:
    key: str
    kind: str  # map | timeseries
    title: str
    detected_class: str
    available: bool
    object_ref: Any = None
    metadata: Dict[str, Any] = None  # type: ignore[assignment]
    error: Optional[str] = None


def select_best_record(records: Sequence[Dict[str, Any]], key: str = "obs_time") -> Optional[Dict[str, Any]]:
    """Deterministically pick the latest valid record from a SunPy/Fido metadata list."""
    valid = [r for r in records if isinstance(r, dict) and r.get(key)]
    if not valid:
        return None
    return max(valid, key=lambda item: str(item.get(key, "")))


def load_local_sunpy_context(products: Sequence[Dict[str, Any]]) -> List[SunPyContextItem]:
    """Load user-configured local SunPy Map/TimeSeries files (strictly context-only)."""
    loaded: List[SunPyContextItem] = []
    seen_keys = set()
    for idx, entry in enumerate(list(products)[:MAX_SUNPY_CONTEXT_PRODUCTS], start=1):
        if not isinstance(entry, dict):
            loaded.append(SunPyContextItem(key=f"item_{idx}", kind="unknown", title=f"Product {idx}", detected_class="", available=False, error="Product configuration must be a dict"))
            continue
        raw_key = str(entry.get("key") or f"item_{idx}").strip()
        full_key = f"sunpy_context_{raw_key}"
        title = str(entry.get("title") or raw_key)
        kind = str(entry.get("kind") or "").strip().lower()
        if full_key in seen_keys:
            loaded.append(SunPyContextItem(key=full_key, kind=kind, title=title, detected_class="", available=False, error=f"Duplicate product key: {full_key}"))
            continue
        seen_keys.add(full_key)
        if kind not in {"map", "timeseries"}:
            loaded.append(SunPyContextItem(key=full_key, kind=kind, title=title, detected_class="", available=False, error="Product kind must be 'map' or 'timeseries'"))
            continue
        path = Path(str(entry.get("path") or ""))
        if not path.is_file():
            loaded.append(SunPyContextItem(key=full_key, kind=kind, title=title, detected_class="", available=False, error=f"File not found: {path}"))
            continue
        expected_class = entry.get("expected_class")
        try:
            if kind == "map":
                if not HAS_SUNPY_MAP:
                    raise RuntimeError("sunpy.map unavailable")
                obj = sunpy_map.Map(str(path))
            else:
                if sunpy_ts is None:
                    try:
                        import sunpy.timeseries as _sunpy_ts  # type: ignore[import-not-found]
                    except (ImportError, AttributeError, OSError) as imp_exc:
                        raise RuntimeError("sunpy.timeseries unavailable") from imp_exc
                else:
                    _sunpy_ts = sunpy_ts
                src = entry.get("source")
                obj = _sunpy_ts.TimeSeries(str(path), source=src) if src else _sunpy_ts.TimeSeries(str(path))
            detected = type(obj).__name__
            if expected_class and detected != expected_class:
                raise ValueError(f"Expected {expected_class}; detected {detected}")
            meta = {"path": str(path), "class": detected, "context_only": True}
            loaded.append(SunPyContextItem(key=full_key, kind=kind, title=title, detected_class=detected, available=True, object_ref=obj, metadata=meta))
        except Exception as exc:
            loaded.append(SunPyContextItem(key=full_key, kind=kind, title=title, detected_class="", available=False, error=f"{type(exc).__name__}: {exc}"))
    return loaded
