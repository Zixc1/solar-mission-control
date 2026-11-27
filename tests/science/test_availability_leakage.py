import unittest
from datetime import datetime, timedelta, timezone

from tests import conftest  # noqa: F401
from solar_mission_control.verification.dst_verification import verify_dst_forecasts


class TestAvailabilityLeakagePrevention(unittest.TestCase):
    def test_unknown_legacy_and_future_first_seen_excluded_from_strict_verification(self):
        ref = datetime(2026, 5, 10, 12, 0, tzinfo=timezone.utc)
        t_target1 = (ref - timedelta(hours=2)).isoformat()
        t_target2 = (ref - timedelta(hours=1)).isoformat()
        forecasts = [
            {"forecast_id": "f1", "model_version": "6.0.0", "horizon_hours": 1, "issued_at": (ref - timedelta(hours=3)).isoformat(), "target_start": t_target1, "dst_nt": -10.0, "persistence": -8.0},
            {"forecast_id": "f2", "model_version": "6.0.0", "horizon_hours": 1, "issued_at": (ref - timedelta(hours=2)).isoformat(), "target_start": t_target2, "dst_nt": -12.0, "persistence": -10.0},
        ]
        observations = {
            t_target1: {"dst": -11.0, "availability_status": "UNKNOWN_LEGACY", "first_seen_at": None},
            t_target2: {"dst": -14.0, "availability_status": "KNOWN", "first_seen_at": (ref + timedelta(minutes=5)).isoformat()},
        }
        strict = verify_dst_forecasts(forecasts, observations, reference_time=ref, allow_legacy=False)
        self.assertEqual(strict["total_matched"], 0)
