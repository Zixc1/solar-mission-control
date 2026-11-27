import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from tests import conftest  # noqa: F401
from solar_mission_control.domain.enums import ReplayPolicy
from solar_mission_control.domain.telemetry import DstObservation, KpObservation, ProtonData, SolarWindData, XRayData
from solar_mission_control.replay.comparison import compare_assessments
from solar_mission_control.replay.engine import ReplayEngine
from solar_mission_control.storage.database import Database
from solar_mission_control.storage.migration_runner import MigrationRunner
from solar_mission_control.storage.observation_versions import ObservationVersionRepository
from solar_mission_control.storage.run_repository import RunRepository
from solar_mission_control.storage.telemetry_repository import TelemetryRepository


class TestReplay(unittest.TestCase):
    def test_deterministic_as_known_then_vs_revised_truth_and_run_id_lookup(self):
        with tempfile.TemporaryDirectory() as td:
            db_path = Path(td) / "replay.db"
            db = Database(db_path)
            MigrationRunner(db).migrate()
            tel = TelemetryRepository(db)
            ver = ObservationVersionRepository(db)
            at = datetime(2026, 5, 10, 12, 0, tzinfo=timezone.utc)

            tel.save_xray([XRayData(at - timedelta(minutes=2), 1e-7, 1e-6, retrieved_at=at.isoformat())])
            tel.save_protons([ProtonData(at - timedelta(minutes=2), 0.3, 0.1, 0.05, retrieved_at=at.isoformat())])
            tel.save_solar_wind([
                SolarWindData(at - timedelta(minutes=m), 430.0, 5.0, 1e5, -2.0, 5.0, source="DSCOVR", active=True)
                for m in range(1, 26 * 60)
            ])
            kps = [KpObservation(at - timedelta(hours=3 * k), 2.0, first_seen_at=(at - timedelta(hours=3 * k) + timedelta(minutes=10)).isoformat()) for k in range(1, 10)]
            tel.save_kp(kps)
            ver.save_kp_versions(kps)
            dsts = [DstObservation(at - timedelta(hours=k), -18.0, first_seen_at=(at - timedelta(hours=k) + timedelta(minutes=5)).isoformat()) for k in range(1, 30)]
            tel.save_dst(dsts)
            ver.save_dst_versions(dsts)
            # Revised Dst arriving 2 hours AFTER simulated clock
            ver.save_dst_versions([DstObservation(at - timedelta(hours=1), -95.0, first_seen_at=(at + timedelta(hours=2)).isoformat())])

            engine = ReplayEngine()
            r1 = engine.replay_at(db_path, at, policy=ReplayPolicy.AS_KNOWN_THEN)
            r2 = engine.replay_at(db_path, at, policy=ReplayPolicy.AS_KNOWN_THEN)
            self.assertEqual(r1.assessment_hash, r2.assessment_hash)
            self.assertEqual(r1.assessment["measurements"]["dst"]["value"], -18.0)
            self.assertFalse(r1.retrospective_analysis)

            rev = engine.replay_at(db_path, at, policy=ReplayPolicy.FINAL_REVISED_TRUTH)
            self.assertTrue(rev.retrospective_analysis)
            self.assertEqual(rev.assessment["measurements"]["dst"]["value"], -95.0)
            comp = compare_assessments(r1.assessment, r1.assessment_hash, rev.assessment, rev.assessment_hash)
            self.assertFalse(comp.identical_hash)

            RunRepository(db).save_run(
                "run-xyz", started_at=at.isoformat(), completed_at=at.isoformat(),
                status="COMPLETED", configuration_hash=r1.configuration_hash,
                input_manifest={}, configuration_redacted={},
            )
            by_id = engine.replay_run_id(db_path, "run-xyz")
            self.assertEqual(by_id.assessment_hash, r1.assessment_hash)
