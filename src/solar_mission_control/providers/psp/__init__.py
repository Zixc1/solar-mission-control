"""Parker Solar Probe provider package (science context only, subprocess-isolated)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any, Dict

from solar_mission_control.core.clock import utcnow, utcnow_iso
from solar_mission_control.domain.enums import ProductStatus, TransportStatus
from solar_mission_control.providers.base import ProviderAdapter
from solar_mission_control.providers.product_result import ProductResult
from solar_mission_control.providers.psp.archive_discovery import discover_newest_archive_date
from solar_mission_control.providers.psp.catalogue import PSP_CATALOGUE, PSPDatasetSpec
from solar_mission_control.providers.psp.cdaweb_adapter import load_via_cdaweb
from solar_mission_control.providers.psp.pyspedas_adapter import load_via_pyspedas
from solar_mission_control.providers.psp.series_validation import PSPSeriesValidation, validate_psp_series
from solar_mission_control.providers.psp.timestamp_conversion import convert_psp_timestamp, convert_timestamp_series
from solar_mission_control.providers.psp.wispr import WISPRStatus, check_wispr_context
from solar_mission_control.providers.psp.worker_manager import WorkerResult, run_isolated_worker


class PSPProvider(ProviderAdapter):
    """Context-only PSP provider running PySPEDAS loads inside a hard-timeout OS subprocess."""

    name = "psp"

    def __init__(
        self,
        enabled: bool = True,
        enable_wispr: bool = True,
        timeout_seconds: float = 45.0,
    ) -> None:
        self.enabled = enabled
        self.enable_wispr = enable_wispr
        self.timeout_seconds = timeout_seconds

    def fetch_products(self, **kwargs: Any) -> Dict[str, ProductResult[Any]]:
        now = utcnow()
        if not self.enabled:
            return {
                "psp": ProductResult(
                    provider="psp",
                    product="psp_context",
                    transport_status=TransportStatus.OK,
                    product_status=ProductStatus.SKIPPED,
                    records={},
                    retrieved_at=utcnow_iso(),
                    error="PSP science context disabled",
                )
            }
        results: Dict[str, ProductResult[Any]] = {}
        for key, spec in PSP_CATALOGUE.items():
            end_dt = now - timedelta(days=spec.default_lag_days)
            start_dt = end_dt - timedelta(hours=6)
            trange = [start_dt.strftime("%Y-%m-%d/%H:%M:%S"), end_dt.strftime("%Y-%m-%d/%H:%M:%S")]
            worker = run_isolated_worker(
                "solar_mission_control.providers.psp.pyspedas_adapter:load_via_pyspedas",
                {"dataset_key": key, "trange": trange},
                timeout_seconds=self.timeout_seconds,
            )
            if worker.ok and worker.payload and worker.payload.get("ok"):
                results[key] = ProductResult(
                    provider="psp",
                    product=key,
                    transport_status=TransportStatus.OK,
                    product_status=ProductStatus.VALID,
                    records=worker.payload,
                    retrieved_at=utcnow_iso(),
                    valid_count=len(worker.payload.get("variables", [])),
                )
            else:
                results[key] = ProductResult(
                    provider="psp",
                    product=key,
                    transport_status=TransportStatus.TIMEOUT if worker.timed_out else TransportStatus.NETWORK_ERROR,
                    product_status=ProductStatus.UNAVAILABLE,
                    records={},
                    retrieved_at=utcnow_iso(),
                    error=worker.error,
                )
        wispr = check_wispr_context(enable_wispr=self.enable_wispr)
        results["wispr"] = ProductResult(
            provider="psp",
            product="wispr",
            transport_status=TransportStatus.OK,
            product_status=ProductStatus.VALID if wispr.available else ProductStatus.SKIPPED,
            records=wispr,
            retrieved_at=utcnow_iso(),
            error=None if wispr.available else wispr.reason,
        )
        return results


__all__ = [
    "PSPDatasetSpec",
    "PSPProvider",
    "PSPSeriesValidation",
    "PSP_CATALOGUE",
    "WISPRStatus",
    "WorkerResult",
    "check_wispr_context",
    "convert_psp_timestamp",
    "convert_timestamp_series",
    "discover_newest_archive_date",
    "load_via_cdaweb",
    "load_via_pyspedas",
    "run_isolated_worker",
    "validate_psp_series",
]
