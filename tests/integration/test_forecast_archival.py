import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from tests import conftest  # noqa: F401
from solar_mission_control.config.models import AppConfig
from solar_mission_control.domain.telemetry import DstObservation, KpObservation, SolarWindData
from solar_mission_control.nowcasting.service import NowcastingService
from solar_mission_control.processing.l1_selection import L1SourceSelection
from solar_mission_control.storage.database import Database
from solar_mission_control.storage.forecast_repository import ForecastRepository
from solar_mission_control.storage.migration_runner import MigrationRunner


class TestForecastArchival(unittest.TestCase):
    def test_forecast_issuance_archives_before_publication_with_full_provenance(self):
        with tempfile.TemporaryDirectory() as td:
            db = Database(Path(td) / "fc.db")
            MigrationRunner(db).migrate()
            repo = ForecastRepository(db)
            svc = NowcastingService(AppConfig(), forecast_repo=repo)
            now = datetime(2026, 5, 10, 12, 0, tzinfo=timezone.utc)
            sw = [SolarWindData(now - timedelta(hours=h), 450.0, 5.0, 1e5, -3.0, 5.0, source="ACE", active=True) for h in range(1, 30)]
            dst = [DstObservation(now - timedelta(hours=h), -20.0) for h in range(1, 30)]
            kp = [KpObservation(now - timedelta(hours=3 * k), 2.5) for k in range(1, 10)]
            issuance = svc.issue(
                solar_wind=sw,
                dst=dst,
                kp=kp,
                l1_selection=L1SourceSelection("ACE", "fleet_recommended", "fleet_recommended"),
                reference_time=now,
                archive=True,
            )
            self.assertTrue(issuance.available)
            archived = repo.list_issuances()
            self.assertEqual(len(archived), 3)  # horizons 1, 3, 6h
            self.assertEqual(archived[0]["selected_l1_source"], "ACE")
            self.assertEqual(archived[0]["configuration_hash"], issuance.configuration_hash)
            self.assertEqual(archived[0]["input_snapshot_id"], issuance.input_snapshot_id)
