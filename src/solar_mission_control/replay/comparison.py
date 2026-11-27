"""Deterministic comparison of two replay results or a replay against a recorded run."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List


@dataclass(frozen=True)
class ReplayComparison:
    identical_hash: bool
    left_hash: str
    right_hash: str
    differences: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _walk_diff(a: Any, b: Any, path: str, out: List[Dict[str, Any]], max_diffs: int = 100) -> None:
    if len(out) >= max_diffs:
        return
    if type(a) is not type(b):
        out.append({"path": path or "$", "left": a, "right": b})
        return
    if isinstance(a, dict):
        for key in sorted(set(a.keys()) | set(b.keys())):
            sub = f"{path}.{key}" if path else str(key)
            if key not in a:
                out.append({"path": sub, "left": "<missing>", "right": b[key]})
            elif key not in b:
                out.append({"path": sub, "left": a[key], "right": "<missing>"})
            else:
                _walk_diff(a[key], b[key], sub, out, max_diffs)
    elif isinstance(a, list):
        if len(a) != len(b):
            out.append({"path": f"{path}.length", "left": len(a), "right": len(b)})
        for i in range(min(len(a), len(b))):
            _walk_diff(a[i], b[i], f"{path}[{i}]", out, max_diffs)
    else:
        if a != b:
            out.append({"path": path or "$", "left": a, "right": b})


def compare_assessments(
    left_assessment: Dict[str, Any],
    left_hash: str,
    right_assessment: Dict[str, Any],
    right_hash: str,
) -> ReplayComparison:
    """Compare deterministic assessment content excluding execution metadata."""
    diffs: List[Dict[str, Any]] = []
    if left_hash != right_hash:
        _walk_diff(left_assessment, right_assessment, "", diffs)
    return ReplayComparison(
        identical_hash=(left_hash == right_hash),
        left_hash=left_hash,
        right_hash=right_hash,
        differences=diffs,
    )
