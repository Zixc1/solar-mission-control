import unittest

from tests import conftest  # noqa: F401
from solar_mission_control.domain.units import MEASUREMENT_SPECS, UNITS_BY_PRODUCT


class TestUnits(unittest.TestCase):
    def test_physical_units_specified_for_all_core_telemetry(self):
        self.assertEqual(MEASUREMENT_SPECS["xray_flux_long"].unit, "W/m^2")
        self.assertEqual(MEASUREMENT_SPECS["proton_flux_10mev"].unit, "pfu")
        self.assertEqual(MEASUREMENT_SPECS["solar_wind_speed"].unit, "km/s")
        self.assertEqual(MEASUREMENT_SPECS["imf_bz"].unit, "nT")
        self.assertEqual(UNITS_BY_PRODUCT["solar_wind"]["speed"], "km/s")
