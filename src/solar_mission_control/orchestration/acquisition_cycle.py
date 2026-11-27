"""Acquisition cycle separating core operational telemetry from optional science context."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from solar_mission_control.config.models import AppConfig
from solar_mission_control.domain.enums import ProductStatus
from solar_mission_control.domain.solar_events import CME, GeomagneticStorm, HighSpeedStream, InterplanetaryShock, SolarEnergeticParticle, SolarFlare
from solar_mission_control.domain.telemetry import DstObservation, KpObservation, ProtonData, SolarWindData, XRayData
from solar_mission_control.observability.metrics import MetricsRegistry
from solar_mission_control.providers.donki import DonkiProvider
from solar_mission_control.providers.noaa import NoaaSwpcProvider
from solar_mission_control.providers.product_result import ProductResult
from solar_mission_control.providers.psp import PSPProvider
from solar_mission_control.providers.sunpy import acquire_solar_imagery, load_local_sunpy_context
from solar_mission_control.storage.database import Database
from solar_mission_control.storage.event_repository import EventRepository
from solar_mission_control.storage.observation_versions import ObservationVersionRepository
from solar_mission_control.storage.telemetry_repository import TelemetryRepository


@dataclass
class AcquiredTelemetry:
    xray: List[XRayData] = field(default_factory=list)
    protons: List[ProtonData] = field(default_factory=list)
    solar_wind: List[SolarWindData] = field(default_factory=list)
    kp: List[KpObservation] = field(default_factory=list)
    dst: List[DstObservation] = field(default_factory=list)
    kp_forecasts: List[Any] = field(default_factory=list)
    probabilities: List[Dict[str, Any]] = field(default_factory=list)
    active_regions: List[Dict[str, Any]] = field(default_factory=list)
    f107: List[Dict[str, Any]] = field(default_factory=list)
    events: Dict[str, List[Any]] = field(default_factory=dict)
    donki_status: str = "UNAVAILABLE"
    donki_endpoints: Dict[str, str] = field(default_factory=dict)
    product_results: Dict[str, ProductResult[Any]] = field(default_factory=dict)
    science_context: Dict[str, Any] = field(default_factory=dict)
    imagery_plates: List[Dict[str, Any]] = field(default_factory=list)


class AcquisitionCycle:
    """Runs core telemetry acquisition and persists raw + normalized provenance records."""

    def __init__(
        self,
        config: AppConfig,
        db: Database,
        noaa: NoaaSwpcProvider,
        donki: DonkiProvider,
        psp: Optional[PSPProvider] = None,
        metrics: Optional[MetricsRegistry] = None,
        science_cache_dir: Optional[Path] = None,
        network_enabled: bool = True,
    ) -> None:
        self.config = config
        self.tel_repo = TelemetryRepository(db)
        self.ver_repo = ObservationVersionRepository(db)
        self.event_repo = EventRepository(db)
        self.noaa = noaa
        self.donki = donki
        self.psp = psp
        self.metrics = metrics
        self.science_cache_dir = science_cache_dir or (config.general.resolved_private_dir / "science_cache")
        self.network_enabled = network_enabled

    def run_core(self) -> AcquiredTelemetry:
        """Acquire operational NOAA SWPC and NASA DONKI products and persist them."""
        noaa_res = self.noaa.fetch_products()
        donki_res = self.donki.fetch_products(lookback_days=self.config.acquisition.donki_lookback_days)

        all_res: Dict[str, ProductResult[Any]] = {**noaa_res, **donki_res}
        if self.metrics is not None:
            for key, res in all_res.items():
                if res.product_status == ProductStatus.INVALID_SCHEMA:
                    self.metrics.inc("schema_validation_failures_total")
                self.metrics.set_valid_observations(key, res.valid_count)

        xray = noaa_res["xray"].records
        protons = noaa_res["protons"].records
        sw = noaa_res["solar_wind"].records
        kp = noaa_res["kp"].records
        dst = noaa_res["dst"].records

        self.tel_repo.save_xray(xray)
        self.tel_repo.save_protons(protons)
        self.tel_repo.save_solar_wind(sw)
        self.tel_repo.save_kp(kp)
        self.tel_repo.save_dst(dst)
        self.ver_repo.save_kp_versions(kp)
        self.ver_repo.save_dst_versions(dst)

        events = {
            "flares": [f.to_dict() for f in donki_res.get("FLR", ProductResult("donki", "FLR", noaa_res["xray"].transport_status, ProductStatus.EMPTY, [])).records],
            "cmes": [c.to_dict() for c in donki_res.get("CME", ProductResult("donki", "CME", noaa_res["xray"].transport_status, ProductStatus.EMPTY, [])).records],
            "cme_analyses": [c.to_dict() for c in donki_res.get("CMEAnalysis", ProductResult("donki", "CMEAnalysis", noaa_res["xray"].transport_status, ProductStatus.EMPTY, [])).records],
            "storms": [s.to_dict() for s in donki_res.get("GST", ProductResult("donki", "GST", noaa_res["xray"].transport_status, ProductStatus.EMPTY, [])).records],
            "shocks": [s.to_dict() for s in donki_res.get("IPS", ProductResult("donki", "IPS", noaa_res["xray"].transport_status, ProductStatus.EMPTY, [])).records],
            "seps": [s.to_dict() for s in donki_res.get("SEP", ProductResult("donki", "SEP", noaa_res["xray"].transport_status, ProductStatus.EMPTY, [])).records],
            "hss": [s.to_dict() for s in donki_res.get("HSS", ProductResult("donki", "HSS", noaa_res["xray"].transport_status, ProductStatus.EMPTY, [])).records],
        }
        for etype, elist in events.items():
            if elist:
                self.event_repo.save_events(etype, elist)

        return AcquiredTelemetry(
            xray=xray,
            protons=protons,
            solar_wind=sw,
            kp=kp,
            dst=dst,
            kp_forecasts=noaa_res["kp_forecast"].records,
            probabilities=noaa_res["flare_probability"].records,
            active_regions=noaa_res["active_regions"].records,
            f107=noaa_res["f107"].records,
            events=events,
            donki_status=self.donki.last_health.status,
            donki_endpoints=self.donki.last_health.endpoint_status,
            product_results=all_res,
        )

    def run_science_context(
        self,
        local_sunpy_products: list[Dict[str, Any]] = (),  # type: ignore[assignment]
        *,
        include_imagery: bool = True,
    ) -> tuple[Dict[str, Any], List[Dict[str, Any]]]:
        """Run slower optional science context (PSP + SunPy Fido/observatory imagery) off the risk path."""
        ctx: Dict[str, Any] = {"context_only": True, "excluded_from_risk": True}
        plates: List[Dict[str, Any]] = []
        if self.psp is not None and self.config.acquisition.enable_psp:
            psp_res = self.psp.fetch_products()
            ctx["psp"] = {k: v.metadata_dict() for k, v in psp_res.items()}
        if include_imagery and self.config.publication.include_images and self.network_enabled:
            plates, sunpy_status = acquire_solar_imagery(
                output_dir=self.science_cache_dir / "latest_imagery",
                fits_cache_dir=self.science_cache_dir / "fits",
                network_enabled=self.network_enabled,
                enable_sunpy=self.config.acquisition.enable_sunpy_context,
                enable_stereo=self.config.acquisition.enable_stereo,
                jsoc_email=os.environ.get("JSOC_EMAIL", ""),
                timeout_seconds=self.config.general.network_timeout_seconds,
            )
            ctx["sunpy"] = sunpy_status
        if local_sunpy_products and self.config.acquisition.enable_sunpy_context:
            items = load_local_sunpy_context(local_sunpy_products)
            ctx["sunpy_local"] = [
                {"key": i.key, "kind": i.kind, "available": i.available, "class": i.detected_class, "error": i.error}
                for i in items
            ]
        return ctx, plates
