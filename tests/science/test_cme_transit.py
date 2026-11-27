import unittest
from datetime import datetime, timezone

from tests import conftest  # noqa: F401
from solar_mission_control.domain.solar_events import CME
from solar_mission_control.science.cme_geometry_screening import screen_cme_geometry
from solar_mission_control.science.cme_transit import dbm_transit_hours
from solar_mission_control.science.cme_uncertainty import estimate_cme_arrival_uncertainty


class TestCMETransit(unittest.TestCase):
    def test_dbm_transit_and_seeded_uncertainty_in_physical_range(self):
        fast_h = dbm_transit_hours(1400.0)
        slow_h = dbm_transit_hours(500.0)
        self.assertLess(fast_h, slow_h)
        self.assertGreater(fast_h, 15.0)
        self.assertLess(slow_h, 120.0)
        cme = CME("cme-1", datetime(2026, 5, 10, 6, 0, tzinfo=timezone.utc), speed_kms=1100.0, longitude_deg=5.0)
        dist = estimate_cme_arrival_uncertainty(cme, n_samples=100, seed=42)
        self.assertIsNotNone(dist)
        self.assertLessEqual(dist.p10_transit_hours, dist.median_transit_hours)
        self.assertLessEqual(dist.median_transit_hours, dist.p90_transit_hours)
        geom = screen_cme_geometry(1100.0, 5.0)
        self.assertIn("not multi-spacecraft stereoscopic", geom.method_disclaimer)
