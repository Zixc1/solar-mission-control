import unittest
from datetime import datetime, timedelta, timezone

from tests import conftest  # noqa: F401
from solar_mission_control.domain.telemetry import SolarWindData
from solar_mission_control.processing.l1_selection import select_nowcast_l1_source
from solar_mission_control.processing.l1_validation import validate_l1_fleet


class TestL1Selection(unittest.TestCase):
    def test_divergence_and_nowcast_source_propagation(self):
        now = datetime(2026, 5, 10, 12, 0, tzinfo=timezone.utc)
        samples = [
            SolarWindData(now - timedelta(minutes=10), 400.0, 5.0, 1e5, 1.0, 4.0, source="DSCOVR", active=True),
            SolarWindData(now - timedelta(minutes=2), 680.0, 12.0, 2e5, -15.0, 18.0, source="ACE", active=False),
        ]
        val = validate_l1_fleet(samples, window_minutes=30, reference_time=now)
        self.assertTrue(val.divergence_detected)
        self.assertEqual(val.fleet_status, "DIVERGENCE_DETECTED")
        self.assertEqual(val.recommended_source, "ACE")
        sel = select_nowcast_l1_source(val)
        self.assertEqual(sel.selected_source, "ACE")
