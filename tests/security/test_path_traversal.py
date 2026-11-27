import tempfile
import unittest
from pathlib import Path

from tests import conftest  # noqa: F401
from solar_mission_control.api.application import MissionControlRouter
from solar_mission_control.api.dependencies import ApiDependencies
from solar_mission_control.config.loader import load_config
from solar_mission_control.observability.metrics import MetricsRegistry
from solar_mission_control.publication.artifact_policy import ArtifactPolicy
from solar_mission_control.storage.database import Database
from solar_mission_control.storage.migration_runner import MigrationRunner
from solar_mission_control.streaming.event_bus import EventBus


class TestPathTraversal(unittest.TestCase):
    def test_ambiguous_encoded_and_traversal_paths_rejected_before_auth(self):
        with tempfile.TemporaryDirectory() as td:
            cfg = load_config(cli_overrides={"general": {"runtime_dir": f"{td}/rt"}, "service": {"api_token": "tok"}})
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
            for bad in ("/../private/databases/telemetry.db", "/api/%2e%2e/health", "/api//nowcast", "/api\\telemetry"):
                resp = router.dispatch("GET", bad, {})
                self.assertEqual(resp.status, 400, f"Expected 400 for {bad}, got {resp.status}")
