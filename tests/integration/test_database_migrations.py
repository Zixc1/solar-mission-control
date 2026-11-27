import tempfile
import unittest
from pathlib import Path

from tests import conftest  # noqa: F401
from solar_mission_control.storage.database import Database
from solar_mission_control.storage.migration_runner import MigrationRunner


class TestDatabaseMigrations(unittest.TestCase):
    def test_migrations_idempotent_and_versioned(self):
        with tempfile.TemporaryDirectory() as td:
            db = Database(Path(td) / "test.db")
            runner = MigrationRunner(db)
            applied_1 = runner.migrate()
            self.assertEqual(len(applied_1), 5)
            self.assertEqual(runner.get_schema_version(), 5)
            applied_2 = runner.migrate()
            self.assertEqual(applied_2, [])
            self.assertEqual(len(runner.applied_migrations()), 5)
