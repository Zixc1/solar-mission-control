import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from tests import conftest  # noqa: F401
from solar_mission_control.domain.telemetry import KpObservation
from solar_mission_control.storage.backup import backup_database, restore_database
from solar_mission_control.storage.database import Database
from solar_mission_control.storage.migration_runner import MigrationRunner
from solar_mission_control.storage.telemetry_repository import TelemetryRepository


class TestBackupRestore(unittest.TestCase):
    def test_online_backup_and_verified_restore(self):
        with tempfile.TemporaryDirectory() as td:
            src_db = Database(Path(td) / "src.db")
            MigrationRunner(src_db).migrate()
            t0 = datetime(2026, 5, 10, 9, 0, tzinfo=timezone.utc)
            TelemetryRepository(src_db).save_kp([KpObservation(t0, 3.0)])
            bkp = backup_database(src_db, Path(td) / "backup.db")
            restored = restore_database(bkp, Path(td) / "restored.db")
            rows = TelemetryRepository(restored).get_kp_range(t0, t0)
            self.assertEqual(len(rows), 1)
            self.assertAlmostEqual(rows[0].kp, 3.0)
