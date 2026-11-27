import unittest
from pathlib import Path

from tests import conftest  # noqa: F401


class TestServiceWorkerPolicy(unittest.TestCase):
    def test_service_worker_explicitly_excludes_api_sse_and_auth(self):
        sw_path = conftest.SRC_DIR / "solar_mission_control" / "assets" / "static" / "service-worker.js"
        text = sw_path.read_text(encoding="utf-8")
        self.assertIn("/api/", text)
        self.assertIn("/events", text)
        self.assertIn("/releases/", text)
        self.assertIn("Authorization", text)
        self.assertNotIn('caches.addAll(["/api/', text)
