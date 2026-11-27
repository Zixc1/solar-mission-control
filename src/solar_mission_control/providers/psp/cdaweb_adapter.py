"""CDAWeb fallback adapter for Parker Solar Probe science context."""

from __future__ import annotations

from typing import Any, Dict, List

from solar_mission_control.providers.psp.catalogue import PSP_CATALOGUE


def load_via_cdaweb(dataset_key: str, start_iso: str, end_iso: str) -> Dict[str, Any]:
    """Fallback loader using NASA CDAWeb (`cdasws`) when PySPEDAS fails."""
    if dataset_key not in PSP_CATALOGUE:
        return {"ok": False, "error": f"Unknown PSP dataset: {dataset_key}", "records": []}
    spec = PSP_CATALOGUE[dataset_key]
    try:
        from cdasws import CdasWs  # type: ignore[import-not-found]
    except ImportError:
        return {"ok": False, "error": "cdasws not installed", "records": []}

    try:
        cdas = CdasWs()
        variables = cdas.get_variables(spec.cdaweb_dataset)
        var_names: List[str] = [v["Name"] for v in (variables or []) if isinstance(v, dict) and "Name" in v][:4]
        if not var_names:
            return {"ok": False, "error": f"No CDAWeb variables for {spec.cdaweb_dataset}", "records": []}
        status, data = cdas.get_data(spec.cdaweb_dataset, var_names, start_iso, end_iso)
        if not data:
            return {"ok": False, "error": f"CDAWeb returned empty data ({status})", "records": []}
        return {
            "ok": True,
            "source": "cdaweb",
            "dataset_key": dataset_key,
            "dataset": spec.cdaweb_dataset,
            "variables": var_names,
            "records": [],
        }
    except Exception as exc:
        return {"ok": False, "error": f"CDAWeb error: {type(exc).__name__}", "records": []}
