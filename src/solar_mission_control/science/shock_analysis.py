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
    summary: str = "No interplanetary shock detected"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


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

    dv = v2 - v1
    n_ratio = (n2 / n1) if n1 > 0 else None
    b_ratio = (b2 / b1) if b1 > 0 else None

    # NaN-safe magnetic coplanarity check
    copl_deg: Optional[float] = None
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
    summary = (
        f"Forward IP shock signature: dV={dv:.0f} km/s, n2/n1={n_ratio:.2f}, B2/B1={b_ratio:.2f}"
        if detected
        else "No interplanetary shock signature"
    )
    return ShockDetection(
        detected=detected,
        delta_speed_kms=round(dv, 1),
        density_ratio=round(n_ratio, 2) if n_ratio is not None else None,
        bt_ratio=round(b_ratio, 2) if b_ratio is not None else None,
        coplanarity_angle_deg=copl_deg,
        summary=summary,
    )
