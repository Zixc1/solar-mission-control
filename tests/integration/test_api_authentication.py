import tempfile
import unittest
from pathlib import Path

from tests import conftest  # noqa: F401
from solar_mission_control.api.application import MissionControlRouter
from solar_mission_control.api.dependencies import ApiDependencies
from solar_mission_control.config.loader import load_config
from solar_mission_control.domain.snapshots import ArtifactEntry, PublicationManifest, PublishedState, ReportSnapshot
from solar_mission_control.observability.metrics import MetricsRegistry
from solar_mission_control.publication.artifact_policy import ArtifactPolicy
from solar_mission_control.storage.database import Database
from solar_mission_control.storage.migration_runner import MigrationRunner
from solar_mission_control.streaming.event_bus import EventBus


class TestApiAuthentication(unittest.TestCase):
    def test_protected_routes_require_bearer_and_get_never_retrains(self):
        with tempfile.TemporaryDirectory() as td:
            cfg = load_config(cli_overrides={
                "general": {"runtime_dir": f"{td}/rt", "profile": "service"},
                "service": {"api_token": "super-secret-token"},
            })
            db = Database(cfg.general.resolved_private_dir / "databases" / "telemetry.db")
            MigrationRunner(db).migrate()
            snap = ReportSnapshot("run-a", "2026-05-10T12:00:00+00:00", {"nowcast": {"available": True, "predictions": {"1h": {"dst_nt": -12.0}}}, "conditions": {}, "risk": {}, "data_quality": {}, "l1_validation": {}})
            manifest = PublicationManifest("pub-a", "run-a", "2026-05-10T12:00:00+00:00", "c", snap.content_hash, False, ())
            recompute_calls = []

            def _recompute():
                recompute_calls.append(1)
                return PublishedState("pub-b", snap, manifest, "2026-05-10T12:01:00+00:00")

            deps = ApiDependencies(
                config=cfg,
                database=db,
                event_bus=EventBus(),
                metrics=MetricsRegistry(),
                artifact_policy=ArtifactPolicy(cfg.general.resolved_private_dir, cfg.general.resolved_published_dir),
                published_state=PublishedState("pub-a", snap, manifest, "2026-05-10T12:00:00+00:00"),
                recompute_callback=_recompute,
            )
            router = MissionControlRouter(deps)
            self.assertEqual(router.dispatch("GET", "/health", {}).status, 200)
            self.assertEqual(router.dispatch("GET", "/api/nowcast", {}).status, 401)
            r_ok = router.dispatch("GET", "/api/nowcast", {"Authorization": "Bearer super-secret-token"})
            self.assertEqual(r_ok.status, 200)
            self.assertEqual(recompute_calls, [])
            # GET on admin recompute -> 405
            self.assertEqual(router.dispatch("GET", "/api/admin/nowcast/recompute", {"Authorization": "Bearer super-secret-token"}).status, 405)
            self.assertEqual(router.dispatch("POST", "/api/admin/nowcast/recompute", {"Authorization": "Bearer super-secret-token"}).status, 200)
            self.assertEqual(recompute_calls, [1])
