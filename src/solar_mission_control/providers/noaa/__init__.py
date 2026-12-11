"""NOAA SWPC unified provider adapter."""

from __future__ import annotations

from typing import Any, Dict

from solar_mission_control.providers.base import ProviderAdapter
from solar_mission_control.providers.noaa.active_regions import fetch_active_regions, magnetic_complexity_flag, parse_active_regions_payload
from solar_mission_control.providers.noaa.alerts import classify_swpc_alerts, fetch_swpc_alerts, parse_swpc_alerts_payload
from solar_mission_control.providers.noaa.dst import fetch_dst, parse_dst_payload
from solar_mission_control.providers.noaa.endpoints import NOAA_ENDPOINTS
from solar_mission_control.providers.noaa.f107 import fetch_f107, fetch_f107_cycle, parse_f107_cycle_payload, parse_f107_payload
from solar_mission_control.providers.noaa.goes_electrons import fetch_goes_electrons, parse_goes_electrons_payload
from solar_mission_control.providers.noaa.goes_protons import fetch_goes_protons, parse_goes_protons_payload
from solar_mission_control.providers.noaa.goes_xray import fetch_goes_xray, parse_goes_xray_payload
from solar_mission_control.providers.noaa.kp_forecasts import fetch_kp_forecasts, parse_kp_forecasts_payload
from solar_mission_control.providers.noaa.kp_observations import fetch_kp_observations, parse_kp_observations_payload
from solar_mission_control.providers.noaa.probabilities import fetch_probabilities, parse_probabilities_payload
from solar_mission_control.providers.noaa.rtsw import fetch_rtsw, parse_rtsw_payloads
from solar_mission_control.providers.product_result import ProductResult
from solar_mission_control.transport.client import TransportClient


class NoaaSwpcProvider(ProviderAdapter):
    """Fetches all operational NOAA SWPC space weather products."""

    name = "noaa"

    def __init__(self, client: TransportClient) -> None:
        self.client = client

    def fetch_products(self, **kwargs: Any) -> Dict[str, ProductResult[Any]]:
        return {
            "xray": fetch_goes_xray(self.client),
            "protons": fetch_goes_protons(self.client),
            "electrons": fetch_goes_electrons(self.client),
            "solar_wind": fetch_rtsw(self.client),
            "kp": fetch_kp_observations(self.client),
            "kp_forecast": fetch_kp_forecasts(self.client),
            "dst": fetch_dst(self.client),
            "flare_probability": fetch_probabilities(self.client),
            "active_regions": fetch_active_regions(self.client),
            "f107": fetch_f107(self.client),
            "f107_cycle": fetch_f107_cycle(self.client),
            "swpc_alerts": fetch_swpc_alerts(self.client),
        }


__all__ = [
    "NOAA_ENDPOINTS",
    "NoaaSwpcProvider",
    "classify_swpc_alerts",
    "fetch_active_regions",
    "fetch_dst",
    "fetch_f107",
    "fetch_f107_cycle",
    "fetch_goes_electrons",
    "fetch_goes_protons",
    "fetch_goes_xray",
    "fetch_kp_forecasts",
    "fetch_kp_observations",
    "fetch_probabilities",
    "fetch_rtsw",
    "fetch_swpc_alerts",
    "magnetic_complexity_flag",
    "parse_active_regions_payload",
    "parse_dst_payload",
    "parse_f107_cycle_payload",
    "parse_f107_payload",
    "parse_goes_electrons_payload",
    "parse_goes_protons_payload",
    "parse_goes_xray_payload",
    "parse_kp_forecasts_payload",
    "parse_kp_observations_payload",
    "parse_probabilities_payload",
    "parse_rtsw_payloads",
    "parse_swpc_alerts_payload",
]
