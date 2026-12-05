import unittest
from datetime import datetime, timedelta, timezone

from tests import conftest  # noqa: F401
from solar_mission_control.domain.telemetry import SolarWindData
from solar_mission_control.science.coupling import (
    compute_magnetosphere_coupling,
    dawn_dusk_electric_field_mv_m,
    dynamic_pressure_npa,
    newell_coupling,
)
from solar_mission_control.science.magnetopause import shue_magnetopause_standoff
from solar_mission_control.science.shock_analysis import magnetic_coplanarity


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

    def test_magnetosphere_coupling_and_coplanarity(self):
        now = datetime(2026, 5, 10, 12, 0, tzinfo=timezone.utc)
        sw = [
            SolarWindData(now - timedelta(minutes=10), 500.0, 6.0, 1e5, -4.0, 7.0, by=3.0, bx=-1.0),
            SolarWindData(now, 650.0, 14.0, 2e5, -12.0, 16.0, by=4.0, bx=-2.5),
        ]
        res = compute_magnetosphere_coupling(sw, kp=5.3)
        self.assertTrue(res["available"])
        self.assertGreater(res["polar_cap_potential_kv"], 20.0)
        # Exact SI Perreault & Akasofu (1978) with v=650, by=4, bz=-12, l0=7 R_E -> ~1622 GW
        self.assertGreater(res["akasofu_epsilon_gw"], 1000.0)
        self.assertLess(res["akasofu_epsilon_gw"], 2500.0)
        self.assertGreater(res["fac_activity_index"], 0.0)

        copl = magnetic_coplanarity((3.0, -1.0, 2.0), (5.0, 4.0, -6.0))
        self.assertEqual(copl["normal_status"], "usable")
        self.assertIsNotNone(copl["theta_bn_deg"])
