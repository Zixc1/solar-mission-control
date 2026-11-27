import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from tests import conftest  # noqa: F401
from solar_mission_control.cli.parser import filter_notebook_argv
from tools.convert_legacy_database import convert_legacy_database


class TestLegacyOutputContracts(unittest.TestCase):
    def test_legacy_v5_database_migration_preserves_unknown_legacy_without_fabricating_timestamps(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "v5_legacy.db"
            dest = Path(td) / "v6_migrated.db"
            with closing(sqlite3.connect(str(src))) as conn:
                conn.execute("CREATE TABLE ts_kp (timestamp TEXT PRIMARY KEY, kp REAL)")
                conn.execute("CREATE TABLE ts_dst (timestamp TEXT PRIMARY KEY, dst REAL)")
                conn.execute("INSERT INTO ts_kp VALUES ('2026-05-10T09:00:00+00:00', 3.33)")
                conn.execute("INSERT INTO ts_dst VALUES ('2026-05-10T10:00:00+00:00', -24.0)")
                conn.commit()

            counts = convert_legacy_database(src, dest)
            self.assertEqual(counts["kp_legacy"], 1)
            self.assertEqual(counts["dst_legacy"], 1)
            with closing(sqlite3.connect(str(dest))) as conn:
                row_kp = conn.execute("SELECT availability_status, first_seen_at, provider_issued_at FROM ts_observation_versions").fetchone()
                row_dst = conn.execute("SELECT availability_status, first_seen_at, provider_issued_at FROM ts_dst_versions").fetchone()
            self.assertEqual(row_kp, ("UNKNOWN_LEGACY", None, None))
            self.assertEqual(row_dst, ("UNKNOWN_LEGACY", None, None))

    def test_notebook_argv_stripping(self):
        self.assertEqual(filter_notebook_argv(["-f", "/tmp/kernel.json", "health"]), ["health"])
