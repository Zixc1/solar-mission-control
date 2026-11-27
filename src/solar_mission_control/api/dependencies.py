"""API state & repository container (read-only over PublishedState during GET requests)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

from solar_mission_control.alerting.incident_manager import IncidentManager
from solar_mission_control.config.models import AppConfig
from solar_mission_control.domain.snapshots import PublishedState
from solar_mission_control.observability.metrics import MetricsRegistry
from solar_mission_control.publication.artifact_policy import ArtifactPolicy
from solar_mission_control.storage.database import Database
from solar_mission_control.storage.delivery_repository import DeliveryRepository
from solar_mission_control.storage.forecast_repository import ForecastRepository
from solar_mission_control.storage.incident_repository import IncidentRepository
from solar_mission_control.streaming.event_bus import EventBus


@dataclass
class ApiDependencies:
    config: AppConfig
    database: Database
    event_bus: EventBus
    metrics: MetricsRegistry
    artifact_policy: ArtifactPolicy
    published_state: Optional[PublishedState] = None
    recompute_callback: Optional[Callable[[], PublishedState]] = None

    @property
    def forecast_repo(self) -> ForecastRepository:
        return ForecastRepository(self.database)

    @property
    def incident_repo(self) -> IncidentRepository:
        return IncidentRepository(self.database)

    @property
    def delivery_repo(self) -> DeliveryRepository:
        return DeliveryRepository(self.database)

    @property
    def incident_manager(self) -> IncidentManager:
        return IncidentManager(self.incident_repo, self.config.alerting)
