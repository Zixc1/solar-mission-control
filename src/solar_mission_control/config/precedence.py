"""Deterministic layered configuration merging (defaults < file < env < CLI)."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Dict, Iterable, Mapping

PRECEDENCE_ORDER = ("defaults", "file", "environment", "cli")


def deep_merge(base: Mapping[str, Any], override: Mapping[str, Any]) -> Dict[str, Any]:
    """Return a new dict merging ``override`` recursively onto ``base`` (ignoring None)."""
    merged = deepcopy(dict(base))
    for key, val in override.items():
        if val is None:
            continue
        if isinstance(val, Mapping) and isinstance(merged.get(key), dict):
            merged[key] = deep_merge(merged[key], val)
        else:
            merged[key] = deepcopy(val)
    return merged


def merge_layers(layers: Iterable[Mapping[str, Any]]) -> Dict[str, Any]:
    """Merge configuration dictionaries in ascending precedence order."""
    result: Dict[str, Any] = {}
    for layer in layers:
        if layer:
            result = deep_merge(result, layer)
    return result
