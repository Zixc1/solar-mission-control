import unittest

from tests import conftest  # noqa: F401
from solar_mission_control.science.coupling import dawn_dusk_electric_field_mv_m, dynamic_pressure_npa, newell_coupling
from solar_mission_control.science.magnetopause import shue_magnetopause_standoff


class TestCouplingPhysics(unittest.TestCase):
    def test_southward_bz_enhances_newell_coupling_and_compresses_magnetopause(self):
        c_south = newell_coupling(600.0, 2.0, -15.0)
        c_north = newell_coupling(600.0, 2.0, +15.0)
        self.assertIsNotNone(c_south)
        self.assertGreater(c_south, c_north * 5.0)
        ey = dawn_dusk_electric_field_mv_m(600.0, -10.0)
        self.assertGreater(ey, 0.0)
        mp_storm = shue_magnetopause_standoff(dynamic_pressure_npa(750.0, 20.0), -20.0)
        self.assertTrue(mp_storm.available)
        self.assertTrue(mp_storm.geosynchronous_compression)
