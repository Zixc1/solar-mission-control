"""NASA DONKI provider adapter honoring cache-before-cooldown and explicit endpoint outcomes."""

from __future__ import annotations

from datetime import timedelta
from typing import Any, Callable, Dict, List

from solar_mission_control.core.clock import utcnow
from solar_mission_control.domain.enums import ProductStatus, TransportStatus
from solar_mission_control.providers.base import ProviderAdapter
from solar_mission_control.providers.donki.endpoints import DONKI_CCMC_ENDPOINTS, DONKI_ENDPOINTS
from solar_mission_control.providers.donki.health import DonkiHealthSummary, classify_donki_health
from solar_mission_control.providers.donki.parsers import (
    parse_cme_analyses,
    parse_cmes,
    parse_enlil,
    parse_flares,
    parse_geomagnetic_storms,
    parse_hss,
    parse_mpc,
    parse_notifications,
    parse_rbe,
    parse_seps,
    parse_shocks,
)
from solar_mission_control.providers.donki.schemas import validate_donki_list
from solar_mission_control.providers.product_result import ProductResult
from solar_mission_control.transport.client import TransportClient

_PARSERS: Dict[str, Callable[[List[Dict[str, Any]]], List[Any]]] = {
    "FLR": parse_flares,
    "CME": parse_cmes,
    "CMEAnalysis": parse_cme_analyses,
    "GST": parse_geomagnetic_storms,
    "IPS": parse_shocks,
    "SEP": parse_seps,
    "HSS": parse_hss,
    "WSAEnlilSimulations": parse_enlil,
    "notifications": parse_notifications,
    "MPC": parse_mpc,
    "RBE": parse_rbe,
}


class DonkiProvider(ProviderAdapter):
    """Acquires NASA DONKI endpoints with explicit schema validation and outage classification."""

    name = "donki"

    def __init__(self, client: TransportClient, api_key: str = "DEMO_KEY", lookback_days: int = 7) -> None:
        self.client = client
        self.api_key = api_key or "DEMO_KEY"
        self.lookback_days = max(1, int(lookback_days))
        self.last_health: DonkiHealthSummary = DonkiHealthSummary(status="UNAVAILABLE", all_core_failed=True)

    def fetch_endpoint(self, endpoint: str, start_date: str, end_date: str) -> ProductResult[List[Any]]:
        ccmc_url = DONKI_CCMC_ENDPOINTS[endpoint]
        ccmc_params = {"startDate": start_date, "endDate": end_date}
        fetch = self.client.fetch_json(ccmc_url, provider="donki", product=endpoint, params=ccmc_params)
        if fetch.status == TransportStatus.HTTP_ERROR:
            api_url = DONKI_ENDPOINTS[endpoint]
            api_params = {"startDate": start_date, "endDate": end_date, "api_key": self.api_key}
            fetch = self.client.fetch_json(api_url, provider="donki", product=endpoint, params=api_params)
        if not fetch.ok:
            return ProductResult.from_transport_failure("donki", endpoint, fetch, [])
        raw_data = [] if (fetch.data is None or fetch.data == "") else fetch.data
        ok_schema, rows, err = validate_donki_list(raw_data, endpoint)
        if not ok_schema:
            return ProductResult(
                provider="donki",
                product=endpoint,
                transport_status=fetch.status,
                product_status=ProductStatus.INVALID_SCHEMA,
                records=[],
                retrieved_at=fetch.retrieved_at,
                provider_issued_at=fetch.provider_issued_at,
                payload_hash=fetch.payload_hash,
                error=err,
            )
        parser = _PARSERS[endpoint]
        records = parser(rows)
        return ProductResult(
            provider="donki",
            product=endpoint,
            transport_status=fetch.status,
            product_status=ProductStatus.VALID if records else ProductStatus.EMPTY,
            records=records,
            retrieved_at=fetch.retrieved_at,
            provider_issued_at=fetch.provider_issued_at,
            payload_hash=fetch.payload_hash,
            valid_count=len(records),
        )

    def fetch_products(self, **kwargs: Any) -> Dict[str, ProductResult[Any]]:
        now = utcnow()
        days = int(kwargs.get("lookback_days", self.lookback_days))
        end_date = kwargs.get("end_date") or now.strftime("%Y-%m-%d")
        start_date = kwargs.get("start_date") or (now - timedelta(days=days)).strftime("%Y-%m-%d")
        endpoints = kwargs.get("endpoints") or tuple(DONKI_ENDPOINTS.keys())

        results: Dict[str, ProductResult[Any]] = {}
        for ep in endpoints:
            results[ep] = self.fetch_endpoint(ep, start_date, end_date)
        self.last_health = classify_donki_health(results)
        return results
