"""Multi-spacecraft L1 consensus and inter-source spread diagnostics."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from statistics import median
from typing import Any, Dict, Optional

from solar_mission_control.processing.l1_validation import L1FleetValidation


@dataclass(frozen=True)
class L1ConsensusDiagnostics:
    available: bool
    source_count: int
    consensus_speed_kms: Optional[float] = None
    consensus_bz_nt: Optional[float] = None
    speed_range_kms: Optional[float] = None
    bz_range_nt: Optional[float] = None
    agreement_status: str = "UNAVAILABLE"

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def compute_l1_consensus(validation: Optional[L1FleetValidation]) -> L1ConsensusDiagnostics:
    """Compute cross-spacecraft median and inter-source ranges (used for sensitivity scaling)."""
    if validation is None:
        return L1ConsensusDiagnostics(available=False, source_count=0)
    eligible = [s for s in validation.sources.values() if s.eligible]
    if not eligible:
        return L1ConsensusDiagnostics(available=False, source_count=0)
    speeds = [s.median_speed for s in eligible if s.median_speed is not None]
    bzs = [s.median_bz for s in eligible if s.median_bz is not None]
    return L1ConsensusDiagnostics(
        available=True,
        source_count=len(eligible),
        consensus_speed_kms=float(median(speeds)) if speeds else None,
        consensus_bz_nt=float(median(bzs)) if bzs else None,
        speed_range_kms=(max(speeds) - min(speeds)) if len(speeds) >= 2 else 0.0,
        bz_range_nt=(max(bzs) - min(bzs)) if len(bzs) >= 2 else 0.0,
        agreement_status=validation.fleet_status,
    )
