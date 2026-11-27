import unittest

from tests import conftest  # noqa: F401
from solar_mission_control.risk.forecast_component import calculate_forecast_component


class TestForecastComponents(unittest.TestCase):
    def test_empty_forecasts_stay_unavailable_not_zero(self):
        score, outlook = calculate_forecast_component([], [])
        self.assertIsNone(score)
        self.assertFalse(outlook.available)
        self.assertEqual(outlook.level, "UNAVAILABLE")
        self.assertIsNone(outlook.peak_kp)
        self.assertIn("kp_forecast", outlook.missing_products)
