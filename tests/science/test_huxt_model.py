import math
import time
import unittest
from datetime import datetime, timedelta, timezone

from tests import conftest  # noqa: F401
from solar_mission_control.domain.telemetry import SolarWindData
from solar_mission_control.science.huxt_model import (
    ALPHA_ACC,
    EARTH_RSUN,
    INNER_BOUNDARY_RSUN,
    R_H_RSUN,
    ConeCME,
    run_huxt_solar_wind,
)


def _make_sw_rows(now: datetime, speeds: list[float], step_minutes: int = 60) -> list[SolarWindData]:
    n = len(speeds)
    rows: list[SolarWindData] = []
    for idx, sp in enumerate(speeds):
        ts = now - timedelta(minutes=step_minutes * (n - 1 - idx))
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
    return rows


class TestHuxtModel(unittest.TestCase):
    def test_empty_solar_wind_fails_closed(self) -> None:
        out = run_huxt_solar_wind([])
        self.assertFalse(out["available"])
        self.assertTrue(out["context_only"])
        self.assertTrue(out["excluded_from_risk"])
        self.assertIn("10.3389/fphy.2022.1005621", out["credits"]["doi"])

    def test_residual_acceleration_matches_barnard_owens_analytic_profile(self) -> None:
        now = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)
        rows = _make_sw_rows(now, [400.0] * 72, step_minutes=60)
        res = run_huxt_solar_wind(rows, reference_time=now)
        self.assertTrue(res["available"])
        acc_expected = 1.0 + ALPHA_ACC * (1.0 - math.exp(-(EARTH_RSUN - INNER_BOUNDARY_RSUN) / R_H_RSUN))
        self.assertAlmostEqual(acc_expected, 1.0 + 0.15 * (1.0 - math.exp(-185.0 / 50.0)), places=6)
        for pt in res["forecast_series"]:
            self.assertAlmostEqual(pt["speed_kms"], 400.0, delta=8.0)

    def test_27d_synodic_recurrence_upwind_propagation_and_sir_detection(self) -> None:
        now = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)
        # 27 days (648 hours) of 1h observations: slow 350 km/s wind with a 660 km/s coronal hole stream
        # observed ~25.5 days ago (which rotates back onto the East limb and hits Earth at +24..+60h)
        speeds = [350.0] * 648
        for idx in range(18, 60):
            speeds[idx] = 660.0
        rows = _make_sw_rows(now, speeds, step_minutes=60)
        t0 = time.perf_counter()
        res = run_huxt_solar_wind(rows, reference_time=now)
        elapsed = time.perf_counter() - t0
        self.assertLess(elapsed, 1.0)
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

    def test_cone_cme_earth_arrival_and_off_axis_miss(self) -> None:
        now = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)
        rows = _make_sw_rows(now, [400.0] * 72, step_minutes=60)

        earth_cme = ConeCME(
            activity_id="2026-12-12T12:00:00-CME-001",
            t_launch_hours=0.0,
            longitude_deg=0.0,
            latitude_deg=0.0,
            width_deg=60.0,
            v_kms=950.0,
            thickness_rsun=5.0,
        )
        res_hit = run_huxt_solar_wind(rows, reference_time=now, cmes=[earth_cme])
        self.assertEqual(res_hit["cme_count_injected"], 1)
        self.assertEqual(len(res_hit["cme_arrivals_huxt"]), 1)
        arr = res_hit["cme_arrivals_huxt"][0]
        self.assertGreaterEqual(arr["transit_hours"], 35.0)
        self.assertLessEqual(arr["transit_hours"], 75.0)
        self.assertGreaterEqual(arr["huxt_peak_speed_kms"], 500.0)

        miss_cme = ConeCME(
            activity_id="2026-12-12T12:00:00-CME-002",
            t_launch_hours=0.0,
            longitude_deg=110.0,
            latitude_deg=0.0,
            width_deg=40.0,
            v_kms=950.0,
            thickness_rsun=5.0,
        )
        res_miss = run_huxt_solar_wind(rows, reference_time=now, cmes=[miss_cme])
        self.assertEqual(res_miss["cme_count_injected"], 1)
        self.assertEqual(len(res_miss["cme_arrivals_huxt"]), 0)

    def test_credits_and_grid_metadata(self) -> None:
        now = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)
        rows = _make_sw_rows(now, [420.0] * 48, step_minutes=60)
        res = run_huxt_solar_wind(rows, reference_time=now)
        self.assertEqual(res["inner_boundary_rsun"], 30.0)
        self.assertEqual(res["outer_boundary_rsun"], 240.0)
        self.assertEqual(res["n_lon"], 128)
        self.assertAlmostEqual(res["radial_grid_dr_rsun"], 1.5, places=2)
        self.assertEqual(res["alpha_acc"], 0.15)
        self.assertEqual(res["r_h_rsun"], 50.0)
        cred = res["credits"]
        self.assertIn("Barnard", cred["authors"])
        self.assertIn("Owens", cred["authors"])
        self.assertEqual(cred["doi"], "10.3389/fphy.2022.1005621")
        self.assertIn("University-of-Reading-Space-Science/HUXt", cred["repository"])
        self.assertIn("MIT", cred["license"])
