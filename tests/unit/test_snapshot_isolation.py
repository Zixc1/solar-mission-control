import unittest

from tests import conftest  # noqa: F401
from solar_mission_control.domain.snapshots import ArtifactEntry, PublicationManifest, PublishedState, ReportSnapshot


class TestSnapshotIsolation(unittest.TestCase):
    def test_deep_immutability_of_snapshot_and_published_state(self):
        snap = ReportSnapshot("run-1", "2026-05-10T12:00:00+00:00", {"risk": {"score": 15, "concerns": ["a"]}})
        with self.assertRaises((TypeError, AttributeError)):
            snap.data["risk"] = {}  # type: ignore[index]
        with self.assertRaises((TypeError, AttributeError)):
            snap.data["risk"]["score"] = 99  # type: ignore[index]
        manifest = PublicationManifest("pub-1", "run-1", "2026-05-10T12:00:00+00:00", "cfg", snap.content_hash, False, ())
        pub = PublishedState("pub-1", snap, manifest, "2026-05-10T12:00:00+00:00")
        with self.assertRaises(AttributeError):
            pub.publication_id = "tampered"  # type: ignore[misc]
