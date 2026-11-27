"""Historical geomagnetic storm analog lookup (context-only reference)."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional

from solar_mission_control.processing.finite_numbers import is_finite_number


def load_historical_storms() -> List[Dict[str, Any]]:
    data_path = Path(__file__).resolve().parent.parent / "assets" / "data" / "historical_storms.json"
    if data_path.is_file():
        return json.loads(data_path.read_text(encoding="utf-8"))
    return []


def find_nearest_storm_analog(
    kp: Optional[float],
    dst_nt: Optional[float] = None,
    speed_kms: Optional[float] = None,
) -> Optional[Dict[str, Any]]:
    """Return closest historical storm reference when geomagnetic conditions are active."""
    if not is_finite_number(kp) or float(kp) < 4.0:
        return None
    storms = load_historical_storms()
    if not storms:
        return None
    best = None
    best_dist = float("inf")
    for storm in storms:
        d = ((float(kp) - float(storm["peak_kp"])) / 2.0) ** 2
        if is_finite_number(dst_nt):
            d += ((float(dst_nt) - float(storm["min_dst_nt"])) / 120.0) ** 2
        if is_finite_number(speed_kms):
            d += ((float(speed_kms) - float(storm["peak_speed_kms"])) / 400.0) ** 2
        dist = math.sqrt(d)
        if dist < best_dist:
            best_dist = dist
            best = {**storm, "distance": round(dist, 3)}
    return best


def find_storm_analogs(
    kp: Optional[float],
    dst_nt: Optional[float] = None,
    speed_kms: Optional[float] = None,
    bz_nt: Optional[float] = None,
    *,
    top_n: int = 3,
) -> List[Dict[str, Any]]:
    """Return top-N normalized storm-pattern analogs (percentage similarity) when disturbed."""
    kp_ok = is_finite_number(kp)
    dst_ok = is_finite_number(dst_nt)
    if not kp_ok and not dst_ok:
        return []
    if (kp_ok and float(kp) < 5.0) and (not dst_ok or float(dst_nt) > -50.0):  # type: ignore[arg-type]
        return []
    if (not kp_ok) and dst_ok and float(dst_nt) > -50.0:  # type: ignore[arg-type]
        return []

    storms = load_historical_storms()
    if not storms:
        return []

    values = {"kp": kp, "dst": dst_nt, "speed": speed_kms, "bz": bz_nt}
    ref_keys = {"kp": "peak_kp", "dst": "min_dst_nt", "speed": "peak_speed_kms", "bz": "min_bz_nt"}
    scales = {"kp": 9.0, "dst": 500.0, "speed": 1200.0, "bz": 50.0}
    weights = {"kp": 0.35, "dst": 0.30, "speed": 0.20, "bz": 0.15}

    scored: List[Dict[str, Any]] = []
    for storm in storms:
        dist = 0.0
        total_w = 0.0
        compared: List[str] = []
        for feat, w in weights.items():
            obs = values.get(feat)
            ref = storm.get(ref_keys[feat])
            if not (is_finite_number(obs) and is_finite_number(ref)):
                continue
            diff = min(1.0, abs(float(obs) - float(ref)) / scales[feat])  # type: ignore[arg-type]
            dist += w * diff
            total_w += w
            compared.append(feat)
        if total_w <= 0.0:
            continue
        similarity = max(0.0, 100.0 * (1.0 - dist / total_w))
        scored.append({
            **storm,
            "similarity": round(similarity, 1),
            "compared_features": compared,
            "source": "Historical Geomagnetic Storm Reference Catalog",
            "disclaimer": "Pattern similarity, not severity similarity or an impact forecast",
        })
    scored.sort(key=lambda item: float(item["similarity"]), reverse=True)
    return scored[: max(0, top_n)]
