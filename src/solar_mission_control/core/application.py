"""Single application facade wiring runtime directories, cycles, API, and replay."""

from __future__ import annotations

import threading
import time
import uuid
from pathlib import Path
from typing import Any, Dict, Optional

from solar_mission_control.alerting.dispatcher import AlertDispatcher
from solar_mission_control.api.application import MissionControlHTTPServer
from solar_mission_control.api.dependencies import ApiDependencies
from solar_mission_control.config.loader import load_config
from solar_mission_control.config.models import AppConfig
from solar_mission_control.core.clock import utcnow
from solar_mission_control.core.lifecycle import LifecycleManager
from solar_mission_control.core.logging_config import configure_logging
from solar_mission_control.domain.snapshots import PublishedState
from solar_mission_control.nowcasting.model_registry import ModelRegistry
from solar_mission_control.nowcasting.service import NowcastingService
from solar_mission_control.observability.metrics import (
    MetricsRegistry,
    get_database_footprint_bytes,
    get_process_memory_rss_bytes,
)
from solar_mission_control.orchestration.acquisition_cycle import AcquiredTelemetry, AcquisitionCycle
from solar_mission_control.orchestration.assessment_cycle import AssessmentCycle
from solar_mission_control.orchestration.forecast_cycle import ForecastCycle
from solar_mission_control.orchestration.publication_cycle import PublicationCycle
from solar_mission_control.providers.donki import DonkiProvider
from solar_mission_control.providers.noaa import NoaaSwpcProvider
from solar_mission_control.providers.psp import PSPProvider
from solar_mission_control.publication.artifact_policy import ArtifactPolicy
from solar_mission_control.publication.snapshot_store import SnapshotStore
from solar_mission_control.replay.engine import ReplayEngine
from solar_mission_control.storage.database import Database
from solar_mission_control.storage.delivery_repository import DeliveryRepository
from solar_mission_control.storage.forecast_repository import ForecastRepository
from solar_mission_control.storage.incident_repository import IncidentRepository
from solar_mission_control.storage.migration_runner import MigrationRunner
from solar_mission_control.storage.raw_archive import RawPayloadArchive
from solar_mission_control.storage.run_repository import RunRepository
from solar_mission_control.streaming.event_bus import EventBus
from solar_mission_control.transport.client import TransportClient


class SolarMissionControlApp:
    """Top-level coordinator managing separated private/published runtime directories."""

    def __init__(self, config: Optional[AppConfig] = None, *, network_enabled: bool = True) -> None:
        self.config = config or load_config()
        configure_logging(self.config.general.log_level, self.config.general.structured_logs)
        self.lifecycle = LifecycleManager()

        self.private_dir = self.config.general.resolved_private_dir
        self.published_dir = self.config.general.resolved_published_dir
        self._init_runtime_tree()

        self.telemetry_db = Database(self.private_dir / "databases" / "telemetry.db")
        MigrationRunner(self.telemetry_db).migrate()

        self.raw_archive = RawPayloadArchive(self.private_dir / "raw_archive")
        self.metrics = MetricsRegistry()
        self.event_bus = EventBus()
        self.model_registry = ModelRegistry()

        self.transport = TransportClient(
            timeout_seconds=self.config.general.network_timeout_seconds,
            network_enabled=network_enabled,
            raw_archive_hook=self.raw_archive.archive_fetch if self.config.general.raw_archive_enabled else None,
            metrics_hook=lambda r: self.metrics.observe_provider_fetch(r.provider or "unknown", r.latency_ms, r.from_cache),
        )
        self.lifecycle.on_shutdown(self.transport.close)

        self.noaa = NoaaSwpcProvider(self.transport)
        self.donki = DonkiProvider(
            self.transport,
            api_key=self.config.acquisition.nasa_api_key,
            lookback_days=self.config.acquisition.donki_lookback_days,
        )
        self.psp = PSPProvider(
            enabled=self.config.acquisition.enable_psp,
            enable_wispr=self.config.acquisition.enable_wispr,
            timeout_seconds=self.config.acquisition.psp_worker_timeout_seconds,
        )

        self.forecast_repo = ForecastRepository(self.telemetry_db)
        self.incident_repo = IncidentRepository(self.telemetry_db)
        self.delivery_repo = DeliveryRepository(self.telemetry_db)
        self.run_repo = RunRepository(self.telemetry_db, runs_dir=self.private_dir / "runs")

        self.nowcasting = NowcastingService(self.config, self.forecast_repo, self.model_registry)
        self.alert_dispatcher = AlertDispatcher(
            self.config.alerting, self.incident_repo, self.delivery_repo
        )
        self.snapshot_store = SnapshotStore(
            self.published_dir,
            self.private_dir / "staging",
            keep_releases=self.config.publication.keep_releases,
            public_artifacts=self.config.publication.public_artifacts,
        )
        self.artifact_policy = ArtifactPolicy(
            private_dir=self.private_dir,
            published_dir=self.published_dir,
            public_artifacts=self.config.publication.public_artifacts,
            require_auth_for_artifacts=self.config.service.require_auth_for_artifacts,
        )

        self.acquisition_cycle = AcquisitionCycle(
            self.config,
            self.telemetry_db,
            self.noaa,
            self.donki,
            self.psp,
            metrics=self.metrics,
            science_cache_dir=self.private_dir / "science_cache",
            network_enabled=network_enabled,
        )
        self.assessment_cycle = AssessmentCycle(self.config, self.telemetry_db, metrics=self.metrics)
        self.forecast_cycle = ForecastCycle(self.nowcasting, metrics=self.metrics)
        self.publication_cycle = PublicationCycle(
            self.config,
            self.snapshot_store,
            run_repo=self.run_repo,
            alert_dispatcher=self.alert_dispatcher,
            event_bus=self.event_bus,
        )
        self.replay_engine = ReplayEngine(self.config, self.model_registry)
        self.recovered_stale_staging_count: int = self.snapshot_store.cleanup_stale_staging()
        self.published_state: Optional[PublishedState] = self.snapshot_store.load_published_state()
        self._api_deps_list: list[ApiDependencies] = []
        self.last_acquired: Optional[AcquiredTelemetry] = None

    def _init_runtime_tree(self) -> None:
        for sub in ("config", "databases", "raw_archive", "runs", "science_cache", "models", "backups", "logs", "staging"):
            (self.private_dir / sub).mkdir(parents=True, exist_ok=True)
        for sub in ("releases", "static"):
            (self.published_dir / sub).mkdir(parents=True, exist_ok=True)

    def run_cycle(
        self,
        *,
        include_science_context: bool = False,
        dry_run_alerts: bool = False,
        run_id: Optional[str] = None,
    ) -> tuple[PublishedState, Dict[str, Any]]:
        rid = run_id or f"run-{utcnow().strftime('%Y%m%dT%H%M%SZ')}-{uuid.uuid4().hex[:8]}"
        cycle_t0 = time.perf_counter()
        core_t0 = time.monotonic()
        t_acq0 = time.perf_counter()
        acquired = self.acquisition_cycle.run_core()
        self.metrics.observe_job_duration("acquisition_core", (time.perf_counter() - t_acq0) * 1000.0)
        if include_science_context:
            t_sci0 = time.perf_counter()
            ctx, plates = self.acquisition_cycle.run_science_context(
                active_regions=acquired.active_regions,
                xray_records=acquired.xray,
            )
            self.metrics.observe_job_duration("acquisition_science", (time.perf_counter() - t_sci0) * 1000.0)
            if self.acquisition_cycle.network_enabled and (time.monotonic() - core_t0) >= 30.0:
                t_refresh0 = time.perf_counter()
                acquired = self.acquisition_cycle.run_core()
                self.metrics.observe_job_duration("acquisition_core", (time.perf_counter() - t_refresh0) * 1000.0)
            acquired.science_context = ctx
            acquired.imagery_plates = plates
            acquired.unavailable_plates = list(ctx.get("unavailable_plates") or [])
        self.last_acquired = acquired
        res = self.assess_and_publish(acquired, run_id=rid, dry_run_alerts=dry_run_alerts)
        self.metrics.observe_job_duration("full_cycle", (time.perf_counter() - cycle_t0) * 1000.0)
        return res

    def assess_and_publish(
        self,
        acquired: AcquiredTelemetry,
        *,
        run_id: str,
        dry_run_alerts: bool = False,
    ) -> tuple[PublishedState, Dict[str, Any]]:
        t_assess0 = time.perf_counter()
        assessed = self.assessment_cycle.run(acquired)
        self.metrics.observe_job_duration("assessment", (time.perf_counter() - t_assess0) * 1000.0)

        t_fc0 = time.perf_counter()
        nowcast = self.forecast_cycle.run(acquired, assessed)
        self.metrics.observe_job_duration("forecast", (time.perf_counter() - t_fc0) * 1000.0)

        t_pub0 = time.perf_counter()
        published, alerts = self.publication_cycle.publish(
            run_id=run_id,
            acquired=acquired,
            assessed=assessed,
            nowcast=nowcast,
            previous_state=self.published_state,
            dry_run_alerts=dry_run_alerts,
        )
        self.metrics.observe_job_duration("publication", (time.perf_counter() - t_pub0) * 1000.0)
        self.metrics.update_resource_gauges(
            memory_rss_bytes=get_process_memory_rss_bytes(),
            active_workers=threading.active_count(),
            database_size_bytes=get_database_footprint_bytes(self.telemetry_db.path),
        )
        self.published_state = published
        for deps in self._api_deps_list:
            deps.published_state = published
        return published, alerts

    def build_api_dependencies(self) -> ApiDependencies:
        def _recompute() -> PublishedState:
            pub, _ = self.run_cycle(include_science_context=False)
            return pub

        deps = ApiDependencies(
            config=self.config,
            database=self.telemetry_db,
            event_bus=self.event_bus,
            metrics=self.metrics,
            artifact_policy=self.artifact_policy,
            published_state=self.published_state,
            recompute_callback=_recompute,
        )
        self._api_deps_list.append(deps)
        return deps

    def create_http_server(self) -> MissionControlHTTPServer:
        return MissionControlHTTPServer(self.build_api_dependencies())

    def close(self) -> None:
        self.lifecycle.stop()
