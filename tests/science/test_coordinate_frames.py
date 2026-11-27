import unittest

from tests import conftest  # noqa: F401
from solar_mission_control.domain.units import MEASUREMENT_SPECS


class TestCoordinateFrames(unittest.TestCase):
    def test_explicit_coordinate_frames_separated(self):
        self.assertEqual(MEASUREMENT_SPECS["imf_bz"].coordinate_frame, "GSM")
        self.assertEqual(MEASUREMENT_SPECS["solar_wind_speed"].coordinate_frame, "GSE")
        self.assertEqual(MEASUREMENT_SPECS["psp_br_rtn"].coordinate_frame, "RTN")
        self.assertEqual(MEASUREMENT_SPECS["kp_index"].coordinate_frame, "PLANETARY_3H")
