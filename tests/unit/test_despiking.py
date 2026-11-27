import unittest
from datetime import datetime, timedelta, timezone

from tests import conftest  # noqa: F401
from solar_mission_control.domain.telemetry import SolarWindData
from solar_mission_control.processing.despiking import despike_solar_wind


class TestDespiking(unittest.TestCase):
    def test_zero_mad_plateau_spike_repaired_and_logged(self):
        t0 = datetime(2026, 5, 10, 12, 0, tzinfo=timezone.utc)
        series = [
            SolarWindData(t0 + timedelta(minutes=i), 400.0 + (1500.0 if i == 5 else 0.0), 5.0, 1e5, -2.0, 5.0, source="DSCOVR", active=True)
            for i in range(11)
        ]
        cleaned, edits = despike_solar_wind(series)
        self.assertLess(cleaned[5].speed, 500.0)
        self.assertEqual(len(edits), 1)
        self.assertEqual(edits[0].field_name, "speed")
        self.assertEqual(edits[0].raw_value, 1900.0)
