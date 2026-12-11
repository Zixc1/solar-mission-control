"""Acquisition cycle separating core operational telemetry from optional science context."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
import concurrent.futures
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from solar_mission_control.config.models import AppConfig
from solar_mission_control.core.clock import utcnow
from solar_mission_control.domain.enums import ProductStatus
from solar_mission_control.domain.solar_events import CME, GeomagneticStorm, HighSpeedStream, InterplanetaryShock, SolarEnergeticParticle, SolarFlare
from solar_mission_control.domain.telemetry import DstObservation, KpObservation, ProtonData, SolarWindData, XRayData
from solar_mission_control.observability.metrics import MetricsRegistry
from solar_mission_control.providers.donki import DonkiProvider
from solar_mission_control.providers.lyra import fetch_lyra_level4_png, fetch_lyra_lytaf_summary
from solar_mission_control.providers.noaa import NoaaSwpcProvider, classify_swpc_alerts
from solar_mission_control.providers.product_result import ProductResult
from solar_mission_control.providers.psp import PSPProvider
from solar_mission_control.providers.sunpy import (
    acquire_aia_ar_cutout_plate,
    acquire_hmi_reprojection_plates,
    acquire_lasco_c2_running_diff_plate,
    acquire_sharp_patch_plate,
    acquire_solar_imagery,
    build_lasco_c2_c3_composite_plate,
    compute_goes_xrs_temperature_em,
    fetch_solo_cdaweb_mag,
    load_local_sunpy_context,
    query_hek_summary,
)
from solar_mission_control.providers.sunpy.imagery import run_with_hard_timeout
from solar_mission_control.science.egypt_geoelectric import acquire_egypt_geoelectric_plate
from solar_mission_control.storage.database import Database
from solar_mission_control.storage.event_repository import EventRepository
from solar_mission_control.storage.observation_versions import ObservationVersionRepository
from solar_mission_control.storage.telemetry_repository import TelemetryRepository


@dataclass
class AcquiredTelemetry:
    xray: List[XRayData] = field(default_factory=list)
    protons: List[ProtonData] = field(default_factory=list)
    electrons: List[Dict[str, Any]] = field(default_factory=list)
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
    f107_cycle: List[Dict[str, Any]] = field(default_factory=list)
    swpc_alerts: List[Dict[str, Any]] = field(default_factory=list)
    swpc_alerts_classified: Dict[str, Any] = field(default_factory=dict)
    unavailable_plates: List[Dict[str, Any]] = field(default_factory=list)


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

        def _donki_records(ep: str) -> List[Dict[str, Any]]:
            res = donki_res.get(ep)
            return [item.to_dict() for item in res.records] if res is not None else []

        events = {
            "flares": _donki_records("FLR"),
            "cmes": _donki_records("CME"),
            "cme_analyses": _donki_records("CMEAnalysis"),
            "storms": _donki_records("GST"),
            "shocks": _donki_records("IPS"),
            "seps": _donki_records("SEP"),
            "hss": _donki_records("HSS"),
            "wsa_enlil": _donki_records("WSAEnlilSimulations"),
            "notifications": _donki_records("notifications"),
            "mpc": _donki_records("MPC"),
            "rbe": _donki_records("RBE"),
        }
        for etype, elist in events.items():
            if elist:
                self.event_repo.save_events(etype, elist)

        swpc_alerts = list(noaa_res["swpc_alerts"].records) if "swpc_alerts" in noaa_res else []
        f107_cycle_rec = list(noaa_res["f107_cycle"].records) if "f107_cycle" in noaa_res else []
        electrons_rec = list(noaa_res["electrons"].records) if "electrons" in noaa_res else []

        return AcquiredTelemetry(
            xray=xray,
            protons=protons,
            electrons=electrons_rec,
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
            f107_cycle=f107_cycle_rec,
            swpc_alerts=swpc_alerts,
            swpc_alerts_classified=classify_swpc_alerts(swpc_alerts),
        )

    def run_science_context(
        self,
        local_sunpy_products: list[Dict[str, Any]] = (),  # type: ignore[assignment]
        *,
        include_imagery: bool = True,
        active_regions: Sequence[Dict[str, Any]] = (),
        xray_records: Sequence[Any] = (),
    ) -> tuple[Dict[str, Any], List[Dict[str, Any]]]:
        """Run slower optional science context (PSP + SunPy Fido/HEK + LYRA + observatory imagery) off risk path."""
        ctx: Dict[str, Any] = {"context_only": True, "excluded_from_risk": True, "unavailable_plates": []}
        plates: List[Dict[str, Any]] = []
        img_out_dir = self.science_cache_dir / "latest_imagery"
        if self.psp is not None and self.config.acquisition.enable_psp:
            psp_res = self.psp.fetch_products()
            ctx["psp"] = {k: v.metadata_dict() for k, v in psp_res.items()}
        jsoc_enabled = os.environ.get("SMC_ENABLE_JSOC", "1").strip().lower() not in ("0", "false", "no", "off")
        jsoc_email = os.environ.get("JSOC_EMAIL", "").strip() if jsoc_enabled else ""
        if include_imagery and self.config.publication.include_images and self.network_enabled:
            plates, sunpy_status = acquire_solar_imagery(
                output_dir=img_out_dir,
                fits_cache_dir=self.science_cache_dir / "fits",
                network_enabled=self.network_enabled,
                enable_sunpy=self.config.acquisition.enable_sunpy_context,
                enable_stereo=self.config.acquisition.enable_stereo,
                jsoc_email=jsoc_email,
                timeout_seconds=self.config.general.network_timeout_seconds,
            )
            ctx["sunpy"] = sunpy_status
            ctx["unavailable_plates"].extend(sunpy_status.get("unavailable") or [])

            # CME-Forge-inspired merged LASCO C2+C3 NRGF composite & C2 running-difference plates
            by_plate_key = {p.get("key"): p for p in plates if isinstance(p, dict)}
            c2_item = by_plate_key.get("lasco_c2")
            c3_item = by_plate_key.get("lasco_c3")
            if c2_item and c3_item and c2_item.get("staged_path") and c3_item.get("staged_path"):
                try:
                    comp_plate = build_lasco_c2_c3_composite_plate(
                        Path(str(c2_item["staged_path"])),
                        Path(str(c3_item["staged_path"])),
                        img_out_dir,
                        obs_time_utc=c2_item.get("observation_time_utc"),
                    )
                    if comp_plate is not None:
                        plates.append(comp_plate)
                except Exception:
                    pass
            try:
                diff_plate = run_with_hard_timeout(
                    acquire_lasco_c2_running_diff_plate,
                    20,
                    img_out_dir,
                    timeout_seconds=min(15, int(self.config.general.network_timeout_seconds)),
                    network_enabled=self.network_enabled,
                )
                if diff_plate is not None:
                    plates.append(diff_plate)
            except Exception:
                pass
            try:
                eg_plate, eg_meta = run_with_hard_timeout(
                    acquire_egypt_geoelectric_plate,
                    25,
                    img_out_dir,
                    timeout_seconds=min(12, int(self.config.general.network_timeout_seconds)),
                    network_enabled=self.network_enabled,
                )
                ctx["egypt_geoelectric"] = eg_meta
                if eg_plate is not None:
                    plates.append(eg_plate)
            except Exception as exc:
                ctx["egypt_geoelectric"] = {"available": False, "context_only": True, "excluded_from_risk": True, "error": type(exc).__name__}

            if self.config.acquisition.enable_lyra:
                lyra_item = fetch_lyra_level4_png(
                    img_out_dir,
                    timeout_seconds=min(20, int(self.config.general.network_timeout_seconds)),
                    network_enabled=self.network_enabled,
                )
                if lyra_item is not None:
                    plates.append(lyra_item)
                    ctx["lyra"] = {
                        "available": True,
                        "filename": lyra_item.get("filename"),
                        "source": lyra_item.get("source"),
                        "url": lyra_item.get("url"),
                        "observation_time_utc": lyra_item.get("observation_time_utc"),
                    }
                else:
                    ctx["lyra"] = {"available": False, "reason": "No valid Level 4 calibrated PNG returned"}
                    ctx["unavailable_plates"].append({
                        "key": "proba2_lyra_l4",
                        "title": "PROBA2/LYRA Level 4 Calibrated Irradiance",
                        "reason": "LYRA daily PNG unavailable",
                    })
                try:
                    now_lytaf = utcnow()
                    ctx["lyra"]["lytaf"] = run_with_hard_timeout(
                        fetch_lyra_lytaf_summary,
                        15,
                        now_lytaf - timedelta(hours=24),
                        now_lytaf,
                    )
                except Exception as exc:
                    ctx["lyra"]["lytaf"] = {"available": False, "error": type(exc).__name__, "event_count": 0}

        if self.config.acquisition.enable_sunpy_context:
            try:
                tem_plate, tem_meta = compute_goes_xrs_temperature_em(
                    xray_records,
                    output_dir=img_out_dir if (include_imagery and self.config.publication.include_images) else None,
                )
                ctx["goes_xrs_tem"] = tem_meta
                if tem_plate is not None:
                    plates.append(tem_plate)
            except Exception as exc:
                ctx["goes_xrs_tem"] = {"available": False, "error": type(exc).__name__}

            if include_imagery and self.config.publication.include_images:
                try:
                    hmi_hint = (ctx.get("sunpy") or {}).get("hmi_magnetogram_fits_path")
                    reproj_plates, reproj_meta = run_with_hard_timeout(
                        acquire_hmi_reprojection_plates,
                        75,
                        img_out_dir,
                        self.science_cache_dir / "fits",
                        hmi_fits_path=hmi_hint,
                        active_regions=active_regions,
                        network_enabled=self.network_enabled,
                        jsoc_email=jsoc_email,
                        timeout_seconds=min(25, int(self.config.general.network_timeout_seconds)),
                    )
                    ctx["hmi_reprojection"] = reproj_meta
                    plates.extend(reproj_plates)
                except Exception as exc:
                    ctx["hmi_reprojection"] = {"available": False, "error": f"{type(exc).__name__}: {exc}"}

        if self.config.acquisition.enable_sunpy_context and self.network_enabled:
            now_dt = utcnow()
            start_iso = (now_dt - timedelta(days=max(1, int(self.config.acquisition.donki_lookback_days)))).strftime("%Y-%m-%dT%H:%M:%S")
            end_iso = now_dt.strftime("%Y-%m-%dT%H:%M:%S")
            jsoc_email = os.environ.get("JSOC_EMAIL", "").strip() if jsoc_enabled else ""
            try:
                hek_summary = run_with_hard_timeout(query_hek_summary, 12, start_iso, end_iso)
                ctx["hek_summary"] = hek_summary
                ctx["hek_flares"] = {
                    "available": bool((hek_summary.get("flares") or []) or hek_summary.get("available")),
                    "count": int((hek_summary.get("counts") or {}).get("FL") or 0),
                    "sample_classes": list(hek_summary.get("sample_classes") or []),
                }
            except Exception as exc:
                ctx["hek_flares"] = {"available": False, "count": 0, "error": type(exc).__name__}

            try:
                ctx["solo_cdaweb_mag"] = run_with_hard_timeout(
                    fetch_solo_cdaweb_mag, 20, self.science_cache_dir / "fits"
                )
            except Exception as exc:
                ctx["solo_cdaweb_mag"] = {"available": False, "error": type(exc).__name__}

            if include_imagery and self.config.publication.include_images and jsoc_email:
                import threading

                sharp_out: list[Any] = []
                cutout_out: list[Any] = []

                def _run_sharp() -> None:
                    try:
                        sharp_out.append((True, acquire_sharp_patch_plate(
                            img_out_dir,
                            self.science_cache_dir / "fits",
                            jsoc_email=jsoc_email,
                            active_regions=active_regions,
                        )))
                    except Exception as exc:
                        sharp_out.append((False, exc))

                def _run_cutout() -> None:
                    try:
                        cutout_out.append((True, acquire_aia_ar_cutout_plate(
                            img_out_dir,
                            self.science_cache_dir / "fits",
                            jsoc_email=jsoc_email,
                            active_regions=active_regions,
                        )))
                    except Exception as exc:
                        cutout_out.append((False, exc))

                t_sharp = threading.Thread(target=_run_sharp, daemon=True)
                t_cut = threading.Thread(target=_run_cutout, daemon=True)
                t_sharp.start()
                t_cut.start()
                t_sharp.join(timeout=120.0)
                t_cut.join(timeout=15.0 if t_sharp.is_alive() else 120.0)

                if sharp_out and sharp_out[0][0]:
                    sharp_plate, sharp_meta = sharp_out[0][1]
                    ctx["hmi_sharp"] = sharp_meta
                    if sharp_plate is not None:
                        plates.append(sharp_plate)
                else:
                    err_s = "TimeoutError" if t_sharp.is_alive() else (type(sharp_out[0][1]).__name__ if sharp_out else "Error")
                    ctx["hmi_sharp"] = {"available": False, "error": err_s}

                if cutout_out and cutout_out[0][0]:
                    cutout_plate, cutout_meta = cutout_out[0][1]
                    ctx["aia_cutout"] = cutout_meta
                    if cutout_plate is not None:
                        plates.append(cutout_plate)
                else:
                    err_c = "TimeoutError" if t_cut.is_alive() else (type(cutout_out[0][1]).__name__ if cutout_out else "Error")
                    ctx["aia_cutout"] = {"available": False, "error": err_c}

        if local_sunpy_products and self.config.acquisition.enable_sunpy_context:
            items = load_local_sunpy_context(local_sunpy_products)
            ctx["sunpy_local"] = [
                {"key": i.key, "kind": i.kind, "available": i.available, "class": i.detected_class, "error": i.error}
                for i in items
            ]
        return ctx, plates
