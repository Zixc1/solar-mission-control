import tempfile
import unittest

from tests import conftest  # noqa: F401
from solar_mission_control.api.application import MissionControlRouter
from solar_mission_control.api.dependencies import ApiDependencies
from solar_mission_control.config.loader import load_config
from solar_mission_control.observability.metrics import MetricsRegistry
from solar_mission_control.publication.artifact_policy import ArtifactPolicy
from solar_mission_control.storage.database import Database
from solar_mission_control.storage.migration_runner import MigrationRunner
from solar_mission_control.streaming.event_bus import EventBus


class TestRequestLimits(unittest.TestCase):
    def test_oversized_uri_and_body_rejected_with_security_headers(self):
        with tempfile.TemporaryDirectory() as td:
            cfg = load_config(cli_overrides={"general": {"runtime_dir": f"{td}/rt"}})
            db = Database(cfg.general.resolved_private_dir / "databases" / "telemetry.db")
            MigrationRunner(db).migrate()
            router = MissionControlRouter(
                ApiDependencies(
                    config=cfg,
                    database=db,
                    event_bus=EventBus(),
                    metrics=MetricsRegistry(),
                    artifact_policy=ArtifactPolicy(cfg.general.resolved_private_dir, cfg.general.resolved_published_dir),
                )
            )
            r_uri = router.dispatch("GET", "/" + "a" * 600, {})
            self.assertEqual(r_uri.status, 414)
            r_body = router.dispatch("POST", "/api/admin/nowcast/recompute", {}, content_length=200_000)
            self.assertEqual(r_body.status, 413)
            self.assertEqual(r_uri.headers.get("X-Content-Type-Options"), "nosniff")
            self.assertNotIn("Access-Control-Allow-Origin", r_uri.headers)
