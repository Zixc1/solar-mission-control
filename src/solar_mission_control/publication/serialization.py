"""JSON-safe value conversion preserving strict finite semantics (NaN/Inf -> None)."""

from __future__ import annotations

import math
from dataclasses import asdict, is_dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path
from types import MappingProxyType
from typing import Any, Mapping

try:
    import numpy as np  # type: ignore[import-not-found]
    HAS_NUMPY = True
except ImportError:
    np = None
    HAS_NUMPY = False


def json_safe_value(value: Any) -> Any:
    """Recursively convert domain objects, datetimes, Paths, Enums, and numpy values for JSON."""
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, str)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, Enum):
        return json_safe_value(value.value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Path):
        return str(value)
    if HAS_NUMPY and np is not None:
        if isinstance(value, np.integer):
            return int(value)
        if isinstance(value, np.floating):
            f = float(value)
            return f if math.isfinite(f) else None
        if isinstance(value, np.bool_):
            return bool(value)
        if isinstance(value, np.ndarray):
            return [json_safe_value(v) for v in value.tolist()]
    if hasattr(value, "to_dict") and callable(value.to_dict):
        return json_safe_value(value.to_dict())
    if is_dataclass(value) and not isinstance(value, type):
        return json_safe_value(asdict(value))
    if isinstance(value, (Mapping, MappingProxyType)):
        return {str(k): json_safe_value(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [json_safe_value(v) for v in value]
    return str(value)
