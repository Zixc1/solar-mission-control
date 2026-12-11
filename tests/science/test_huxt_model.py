import math
import unittest
from datetime import datetime, timedelta, timezone

from tests import conftest  # noqa: F401
from solar_mission_control.domain.telemetry import SolarWindData
from solar_mission_control.science.huxt_model import run_huxt_solar_wind


class TestHuxtModel(unittest.TestCase):
    def test_empty_solar_wind_fails_closed(self) -> None:
        out = run_huxt_solar_wind([])
        self.assertFalse(out["available"])
        self.assertTrue(out["context_only"])
        self.assertTrue(out["excluded_from_risk"])

    def test_huxt_upwind_propagation_and_sir_detection(self) -> None:
        now = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)
        # Build a stream transition with a fast stream (640 km/s) in the incoming Carrington longitudes
        # (last ~30 bins of recent[::-1], corresponding to 24-72h ahead of Earth)
        rows = []
        for idx in range(180):
            ts = now - timedelta(minutes=10 * (180 - idx))
            if 10 <= idx <= 45:
                sp = 640.0
            else:
                sp = 350.0
            rows.append(
                SolarWindData(
                    timestamp=ts,
                    speed=sp,
                    density=5.0,
                    temperature=1e5,
                    bz=-2.0,
                    bt=6.0,
                    source="SOLAR-1",
                    active=True,
                )
            )
        res = run_huxt_solar_wind(rows, reference_time=now)
        self.assertTrue(res["available"])
        self.assertTrue(res["context_only"])
        self.assertTrue(res["excluded_from_risk"])
        self.assertEqual(len(res["ecliptic_ring_speeds_kms"]), 36)
        self.assertGreaterEqual(len(res["forecast_series"]), 8)
        for v in res["ecliptic_ring_speeds_kms"]:
            self.assertTrue(math.isfinite(v))
            self.assertGreaterEqual(v, 200.0)
            self.assertLessEqual(v, 1600.0)
        for pt in res["forecast_series"]:
            self.assertTrue(math.isfinite(pt["speed_kms"]))
            self.assertGreaterEqual(pt["speed_kms"], 200.0)
        self.assertTrue(res["stream_interaction_detected"])
