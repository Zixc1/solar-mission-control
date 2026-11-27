"""Single-context immutable ReportSnapshot builder."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

from solar_mission_control.config.models import AppConfig
from solar_mission_control.core.clock import utcnow_iso
from solar_mission_control.domain.assessments import RiskAssessment
from solar_mission_control.domain.forecasts import ForecastIssuance, ForecastOutlook
from solar_mission_control.domain.provenance import DespikeEdit
from solar_mission_control.domain.quality import DataQualityReport
from solar_mission_control.domain.snapshots import ReportSnapshot
from solar_mission_control.domain.telemetry import Measurement
from solar_mission_control.processing.l1_consensus import L1ConsensusDiagnostics
from solar_mission_control.processing.l1_validation import L1FleetValidation
from solar_mission_control.publication.serialization import json_safe_value


def build_report_snapshot(
    *,
    run_id: str,
    config: AppConfig,
    measurements: Dict[str, Measurement],
    quality: DataQualityReport,
    risk: RiskAssessment,
    outlook: ForecastOutlook,
    nowcast: Optional[ForecastIssuance] = None,
    l1_validation: Optional[L1FleetValidation] = None,
    l1_consensus: Optional[L1ConsensusDiagnostics] = None,
    events: Optional[Dict[str, List[Any]]] = None,
    diagnostics: Optional[Dict[str, Any]] = None,
    timeline: Optional[Sequence[Dict[str, Any]]] = None,
    despike_edits: Sequence[DespikeEdit] = (),
    science_context: Optional[Dict[str, Any]] = None,
    generated_at: Optional[str] = None,
) -> ReportSnapshot:
    """Assemble one immutable ReportSnapshot consumed identically by JSON, HTML, text, PDF, and API."""
    gen_ts = generated_at or utcnow_iso()
    payload = json_safe_value({
        "configuration_hash": config.configuration_hash(),
        "conditions": {
            "measurements": {k: v.to_dict() for k, v in sorted(measurements.items())},
            "xray": {"flux_long": measurements["xray_flux"].value if "xray_flux" in measurements else None},
            "protons": {"flux_10mev": measurements["proton_flux_10mev"].value if "proton_flux_10mev" in measurements else None},
            "solar_wind": {
                "speed": measurements["solar_wind_speed"].value if "solar_wind_speed" in measurements else None,
                "density": measurements["solar_wind_density"].value if "solar_wind_density" in measurements else None,
                "bz": measurements["imf_bz"].value if "imf_bz" in measurements else None,
                "bt": measurements["imf_bt"].value if "imf_bt" in measurements else None,
                "source": measurements["solar_wind_speed"].source if "solar_wind_speed" in measurements else None,
            },
            "geomagnetic": {
                "kp": measurements["kp"].value if "kp" in measurements else None,
                "dst": measurements["dst"].value if "dst" in measurements else None,
            },
        },
        "data_quality": quality.to_dict(),
        "risk": risk.to_dict(),
        "forecast_outlook": outlook.to_dict(),
        "nowcast": nowcast.to_dict() if nowcast is not None else {"available": False, "reason": "not_issued"},
        "l1_validation": l1_validation.to_dict() if l1_validation is not None else {"fleet_status": "UNAVAILABLE"},
        "l1_consensus": l1_consensus.to_dict() if l1_consensus is not None else {"available": False},
        "events": events or {},
        "diagnostics": diagnostics or {},
        "timeline": list(timeline or []),
        "despike_edits": [e.to_dict() for e in despike_edits],
        "science_context": science_context or {"context_only": True, "excluded_from_risk": True},
    })
    return ReportSnapshot(run_id=run_id, generated_at=gen_ts, data=payload, schema_version="6.0")
