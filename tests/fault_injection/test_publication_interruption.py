import json
import tempfile
import unittest
from pathlib import Path

from tests import conftest  # noqa: F401
from solar_mission_control.core.exceptions import PublicationError
from solar_mission_control.domain.snapshots import ReportSnapshot
from solar_mission_control.publication.atomic_writer import atomic_write_json
from solar_mission_control.publication.snapshot_store import SnapshotStore


class TestPublicationInterruption(unittest.TestCase):
    def test_failed_staging_does_not_corrupt_previous_current_pointer(self):
        with tempfile.TemporaryDirectory() as td:
            store = SnapshotStore(Path(td) / "pub", Path(td) / "priv" / "staging")
            s1 = ReportSnapshot("run-1", "2026-05-10T12:00:00+00:00", {"risk": {"score": 10}})
            store.publish(s1, "pub-1", "cfg1")

            def _boom(stage, reg):
                raise RuntimeError("disk full mid-stage")

            s2 = ReportSnapshot("run-2", "2026-05-10T12:05:00+00:00", {"risk": {"score": 99}})
            with self.assertRaises(PublicationError):
                store.publish(s2, "pub-2", "cfg1", artifact_writer=_boom)

            cur = store.load_current()
            self.assertIsNotNone(cur)
            self.assertEqual(cur["pointer"]["publication_id"], "pub-1")
            self.assertEqual(cur["snapshot"]["risk"]["score"], 10)
            self.assertFalse((Path(td) / "pub" / "releases" / "pub-2").exists())
