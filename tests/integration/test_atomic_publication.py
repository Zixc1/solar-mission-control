import tempfile
import unittest
from pathlib import Path

from tests import conftest  # noqa: F401
from solar_mission_control.domain.snapshots import ReportSnapshot
from solar_mission_control.publication.atomic_writer import atomic_write_text
from solar_mission_control.publication.snapshot_store import SnapshotStore


class TestAtomicPublication(unittest.TestCase):
    def test_publish_writes_release_and_current_pointer(self):
        with tempfile.TemporaryDirectory() as td:
            store = SnapshotStore(Path(td) / "published", Path(td) / "private" / "staging", keep_releases=2)
            for idx in range(3):
                snap = ReportSnapshot(f"run-{idx}", f"2026-05-10T12:0{idx}:00+00:00", {"risk": {"score": idx}})
                store.publish(
                    snap,
                    f"pub-{idx}",
                    "cfg123",
                    artifact_writer=lambda stage, reg: reg.register_file(
                        "report_txt", atomic_write_text(stage / "report.txt", "ok")
                    ),
                )
            cur = store.load_current()
            self.assertIsNotNone(cur)
            self.assertEqual(cur["pointer"]["publication_id"], "pub-2")
            releases = list((Path(td) / "published" / "releases").iterdir())
            self.assertEqual(len(releases), 2)
