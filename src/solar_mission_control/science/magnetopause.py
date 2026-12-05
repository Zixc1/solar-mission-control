"""Shue et al. (1998) empirical magnetopause standoff distance model."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any, Dict, Optional

from solar_mission_control.processing.finite_numbers import is_finite_number


@dataclass(frozen=True)
class MagnetopauseResult:
    available: bool
    standoff_re: Optional[float] = None
    geosynchronous_compression: bool = False
    units: str = "R_E"
    model: str = "Shue_1998"
    screen_note: str = "Subsolar magnetopause compression screen (6.6 R_E); flank/nightside GEO exposure depends on spacecraft local time."

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def shue_magnetopause_standoff(
    pdyn_npa: Optional[float],
    bz_nt: Optional[float],
) -> MagnetopauseResult:
    """Compute subsolar magnetopause distance r0 in Earth radii (GEO orbit = 6.6 R_E)."""
    if not (is_finite_number(pdyn_npa) and is_finite_number(bz_nt)):
        return MagnetopauseResult(available=False)
    p = float(pdyn_npa)
    if p <= 0.0:
        return MagnetopauseResult(available=False)
    bz = float(bz_nt)
    r0 = (10.22 + 1.29 * math.tanh(0.184 * (bz + 8.14))) * (p ** (-1.0 / 6.6))
    return MagnetopauseResult(
        available=True,
        standoff_re=round(r0, 2),
        geosynchronous_compression=r0 <= 6.6,
    )
