"""PySPEDAS primary loader adapter for PSP (executed inside subprocess worker)."""

from __future__ import annotations

from typing import Any, Dict, List

from solar_mission_control.providers.psp.catalogue import PSP_CATALOGUE


def load_via_pyspedas(dataset_key: str, trange: List[str]) -> Dict[str, Any]:
    """Attempt to load a PSP dataset using PySPEDAS if installed."""
    if dataset_key not in PSP_CATALOGUE:
        return {"ok": False, "error": f"Unknown PSP dataset: {dataset_key}", "records": []}
    spec = PSP_CATALOGUE[dataset_key]
    try:
        import pyspedas  # type: ignore[import-not-found]
    except ImportError:
        return {"ok": False, "error": "pyspedas not installed", "records": []}

    psp_mod = getattr(pyspedas, "psp", None) or getattr(getattr(pyspedas, "projects", None), "psp", None)
    loader = getattr(psp_mod, spec.pyspedas_loader, None) if psp_mod is not None else None
    if loader is None:
        return {"ok": False, "error": f"PySPEDAS loader {spec.pyspedas_loader!r} unavailable", "records": []}

    for dtype in spec.datatypes:
        try:
            tvars = loader(trange=trange, datatype=dtype, notplot=True)
            if tvars:
                return {
                    "ok": True,
                    "source": "pyspedas",
                    "dataset_key": dataset_key,
                    "datatype": dtype,
                    "variables": sorted(tvars.keys()) if isinstance(tvars, dict) else [],
                    "records": [],
                }
        except Exception:
            continue
    return {"ok": False, "error": f"No PySPEDAS data for {dataset_key} in {trange}", "records": []}
