import unittest
from datetime import datetime, timedelta, timezone

from tests import conftest  # noqa: F401
from solar_mission_control.verification.chronological_split import purged_walk_forward_splits
from solar_mission_control.verification.kp_three_way import verify_kp_three_way
from solar_mission_control.verification.promotion_gate import evaluate_promotion_gate


class TestChronologicalVerification(unittest.TestCase):
    def test_purged_splits_three_way_kp_and_promotion_gate(self):
        t0 = datetime(2026, 5, 1, 0, 0, tzinfo=timezone.utc)
        stamps = [t0 + timedelta(hours=i) for i in range(60)]
        folds = purged_walk_forward_splits(stamps, n_splits=3, purge_gap_hours=6, min_train_size=24)
        self.assertEqual(len(folds), 3)
        for fold in folds:
            self.assertGreaterEqual((fold.test_start - fold.train_end).total_seconds(), 6 * 3600)

        kp3 = verify_kp_three_way(
            {"2026-05-01T03:00:00+00:00": 4.0, "2026-05-01T06:00:00+00:00": 5.3, "2026-05-01T09:00:00+00:00": 3.0},
            {"2026-05-01T03:00:00+00:00": 4.3, "2026-05-01T06:00:00+00:00": 5.0, "2026-05-01T09:00:00+00:00": 3.3},
            {"2026-05-01T03:00:00+00:00": 2.0, "2026-05-01T06:00:00+00:00": 2.0, "2026-05-01T09:00:00+00:00": 2.0},
            {"2026-05-01T03:00:00+00:00": 4.0, "2026-05-01T06:00:00+00:00": 5.0, "2026-05-01T09:00:00+00:00": 3.0},
        )
        self.assertTrue(kp3["available"])
        self.assertEqual(kp3["common_target_count"], 3)

        bad_gate = evaluate_promotion_gate({"eval_samples": 10})
        self.assertFalse(bad_gate.passed)
        good_gate = evaluate_promotion_gate({
            "eval_samples": 45, "skill_vs_persistence": 0.15, "storm_samples": 6,
            "empirical_coverage": 0.90, "mean_interval_width_nt": 35.0,
            "availability_aware": True, "untouched_eval_period": True, "source_switch_checked": True,
        })
        self.assertTrue(good_gate.passed)
