"""Interplanetary shock jump and Rankine-Hugoniot coplanarity screening."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any, Dict, Optional, Sequence

from solar_mission_control.domain.telemetry import SolarWindData
from solar_mission_control.processing.finite_numbers import is_finite_number


@dataclass(frozen=True)
class ShockDetection:
    detected: bool
    delta_speed_kms: Optional[float] = None
    density_ratio: Optional[float] = None
    bt_ratio: Optional[float] = None
    coplanarity_angle_deg: Optional[float] = None
    summary: str = "No interplanetary shock candidate"
    candidate_confidence: str = "none"
    temperature_ratio: Optional[float] = None
    normal_status: str = "degenerate"
    normal_vector: Optional[list[float]] = None
    detection_window_end_utc: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _cross(a: tuple[float, float, float], b: tuple[float, float, float]) -> tuple[float, float, float]:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def magnetic_coplanarity(
    b1: tuple[Optional[float], Optional[float], Optional[float]],
    b2: tuple[Optional[float], Optional[float], Optional[float]],
) -> Dict[str, Any]:
    """Rankine-Hugoniot 3D magnetic coplanarity normal and shock obliquity theta_Bn."""
    if not all(is_finite_number(x) for x in (*b1, *b2)):
        return {
            "theta_bn_deg": None,
            "normal_vector": None,
            "normal_status": "degenerate",
            "normal_method": "magnetic_coplanarity",
        }
    v1 = (float(b1[0]), float(b1[1]), float(b1[2]))  # type: ignore[arg-type]
    v2 = (float(b2[0]), float(b2[1]), float(b2[2]))  # type: ignore[arg-type]
    db = (v2[0] - v1[0], v2[1] - v1[1], v2[2] - v1[2])
    b2xb1 = _cross(v2, v1)
    normal = _cross(db, b2xb1)
    normal_mag = math.sqrt(sum(x * x for x in normal))
    b1_mag = math.sqrt(sum(x * x for x in v1))
    cross_mag = math.sqrt(sum(x * x for x in b2xb1))
    if (
        not (math.isfinite(normal_mag) and math.isfinite(b1_mag) and math.isfinite(cross_mag))
        or normal_mag < 1e-6
        or b1_mag < 1e-6
        or cross_mag < 1e-6
    ):
        return {
            "theta_bn_deg": None,
            "normal_vector": None,
            "normal_status": "degenerate",
            "normal_method": "magnetic_coplanarity",
        }
    n = [x / normal_mag for x in normal]
    cosine = min(1.0, abs(v1[0] * n[0] + v1[1] * n[1] + v1[2] * n[2]) / b1_mag)
    return {
        "theta_bn_deg": round(math.degrees(math.acos(cosine)), 1),
        "normal_vector": [round(x, 5) for x in n],
        "normal_status": "usable",
        "normal_method": "magnetic_coplanarity",
    }


def detect_interplanetary_shock(samples: Sequence[SolarWindData]) -> ShockDetection:
    """Screen for forward IP shocks using upstream/downstream jumps with NaN-safe coplanarity."""
    valid = [s for s in samples if is_finite_number(s.speed) and is_finite_number(s.density) and is_finite_number(s.bt)]
    if len(valid) < 10:
        return ShockDetection(detected=False, summary="Insufficient finite L1 samples for shock screening")

    ordered = sorted(valid, key=lambda x: x.timestamp)
    mid = len(ordered) // 2
    up = ordered[max(0, mid - 5):mid]
    dn = ordered[mid:min(len(ordered), mid + 5)]
    if not up or not dn:
        return ShockDetection(detected=False)

    v1 = sum(x.speed for x in up) / len(up)
    v2 = sum(x.speed for x in dn) / len(dn)
    n1 = sum(x.density for x in up) / len(up)
    n2 = sum(x.density for x in dn) / len(dn)
    b1 = sum(x.bt for x in up) / len(up)
    b2 = sum(x.bt for x in dn) / len(dn)
    t1_vals = [x.temperature for x in up if is_finite_number(x.temperature) and x.temperature > 0]
    t2_vals = [x.temperature for x in dn if is_finite_number(x.temperature) and x.temperature > 0]
    temp_ratio = (
        round((sum(t2_vals) / len(t2_vals)) / (sum(t1_vals) / len(t1_vals)), 2)
        if t1_vals and t2_vals
        else None
    )

    dv = v2 - v1
    n_ratio = (n2 / n1) if n1 > 0 else None
    b_ratio = (b2 / b1) if b1 > 0 else None

    def _mean_vec(group: Sequence[SolarWindData]) -> tuple[Optional[float], Optional[float], Optional[float]]:
        bxs = [float(x.bx) for x in group if is_finite_number(getattr(x, "bx", None))]
        bys = [float(x.by) for x in group if is_finite_number(getattr(x, "by", None))]
        bzs = [float(x.bz) for x in group if is_finite_number(x.bz)]
        return (
            sum(bxs) / len(bxs) if bxs else None,
            sum(bys) / len(bys) if bys else None,
            sum(bzs) / len(bzs) if bzs else None,
        )

    copl = magnetic_coplanarity(_mean_vec(up), _mean_vec(dn))
    copl_deg: Optional[float] = copl["theta_bn_deg"]
    normal_status = str(copl["normal_status"])
    normal_vec = copl["normal_vector"]
    if copl_deg is None:
        bz1 = [x.bz for x in up if is_finite_number(x.bz)]
        bz2 = [x.bz for x in dn if is_finite_number(x.bz)]
        if bz1 and bz2 and b1 > 0 and b2 > 0:
            cos_theta = max(-1.0, min(1.0, (sum(bz1) / len(bz1)) * (sum(bz2) / len(bz2)) / (b1 * b2)))
            copl_deg = round(math.degrees(math.acos(cos_theta)), 1)

    detected = bool(
        dv >= 50.0
        and n_ratio is not None and n_ratio >= 1.5
        and b_ratio is not None and b_ratio >= 1.4
    )
    if not detected:
        confidence = "none"
    elif dv >= 75.0 and n_ratio is not None and n_ratio >= 1.8 and b_ratio is not None and b_ratio >= 1.6:
        confidence = "high"
    else:
        confidence = "moderate"
    summary = (
        f"Forward IP shock candidate: dV={dv:.0f} km/s, n2/n1={n_ratio:.2f}, B2/B1={b_ratio:.2f}"
        if detected
        else "No interplanetary shock candidate"
    )
    return ShockDetection(
        detected=detected,
        delta_speed_kms=round(dv, 1),
        density_ratio=round(n_ratio, 2) if n_ratio is not None else None,
        bt_ratio=round(b_ratio, 2) if b_ratio is not None else None,
        coplanarity_angle_deg=copl_deg,
        summary=summary,
        candidate_confidence=confidence,
        temperature_ratio=temp_ratio,
        normal_status=normal_status,
        normal_vector=normal_vec,
        detection_window_end_utc=ordered[-1].timestamp.isoformat(),
    )
