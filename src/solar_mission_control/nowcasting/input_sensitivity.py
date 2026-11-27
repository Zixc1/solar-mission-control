"""Deterministic L1-spread-aware input sensitivity diagnostics (separate from conformal intervals)."""

from __future__ import annotations

from typing import Any, Dict, Optional

from solar_mission_control.nowcasting.physical_model import predict_dst_physical
from solar_mission_control.processing.l1_consensus import L1ConsensusDiagnostics
from solar_mission_control.science.coupling import dawn_dusk_electric_field_mv_m


def compute_input_sensitivity(
    *,
    current_dst_nt: float,
    speed_kms: float,
    bz_nt: float,
    pdyn_npa: float,
    horizon_hours: int,
    l1_consensus: Optional[L1ConsensusDiagnostics] = None,
) -> Dict[str, Any]:
    """Perturb speed and Bz by inter-spacecraft spread (kept strictly separate from conformal CI)."""
    dv = max(25.0, float(l1_consensus.speed_range_kms or 0.0)) if l1_consensus and l1_consensus.available else 35.0
    dbz = max(1.5, float(l1_consensus.bz_range_nt or 0.0)) if l1_consensus and l1_consensus.available else 2.0

    ey_base = dawn_dusk_electric_field_mv_m(speed_kms, bz_nt) or 0.0
    ey_low = dawn_dusk_electric_field_mv_m(max(200.0, speed_kms - dv), bz_nt + dbz) or 0.0
    ey_high = dawn_dusk_electric_field_mv_m(speed_kms + dv, bz_nt - dbz) or 0.0

    base = predict_dst_physical(current_dst_nt, ey_base, pdyn_npa, horizon_hours)
    mild = predict_dst_physical(current_dst_nt, ey_low, pdyn_npa, horizon_hours)
    severe = predict_dst_physical(current_dst_nt, ey_high, pdyn_npa, horizon_hours)

    return {
        "kind": "l1_input_sensitivity_diagnostic",
        "separate_from_conformal_uncertainty": True,
        "horizon_hours": horizon_hours,
        "delta_speed_kms": round(dv, 1),
        "delta_bz_nt": round(dbz, 2),
        "baseline_dst_nt": base,
        "mild_bound_dst_nt": max(mild, severe),
        "severe_bound_dst_nt": min(mild, severe),
        "sensitivity_span_nt": round(abs(mild - severe), 2),
    }
