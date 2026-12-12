import unittest
from datetime import datetime, timezone

from tests import conftest  # noqa: F401
from solar_mission_control.science.solar_mach import (
    SOLAR_MACH_CREDITS,
    compute_solar_mach_connectivity,
    parker_spiral_footpoint_deg,
)


class TestSolarMachConnectivity(unittest.TestCase):
    def test_earth_parker_spiral_footpoint_physics(self) -> None:
        # At 400 km/s, Earth's Parker spiral footpoint is ~W61 (+60.7 deg)
        fp_400 = parker_spiral_footpoint_deg(0.0, 1.0, 400.0)
        self.assertAlmostEqual(fp_400, 60.7, delta=1.5)

        # Faster solar wind (700 km/s) produces a tighter / less wound spiral (~W35)
        fp_700 = parker_spiral_footpoint_deg(0.0, 1.0, 700.0)
        self.assertAlmostEqual(fp_700, 34.7, delta=1.5)
        self.assertLess(fp_700, fp_400)

    def test_constellation_and_sep_connectivity_levels(self) -> None:
        now = datetime(2026, 12, 12, 12, 0, tzinfo=timezone.utc)

        res_well = compute_solar_mach_connectivity(
            400.0,
            reference_time=now,
            active_regions_disc=[{"region": "4587", "location": "S02W58", "lon_deg": 58.0}],
        )
        self.assertTrue(res_well["available"])
        self.assertTrue(res_well["context_only"])
        self.assertTrue(res_well["excluded_from_risk"])
        self.assertEqual(res_well["earth_sep_connectivity"], "WELL_CONNECTED")
        ids = [sc["id"] for sc in res_well["spacecraft"]]
        self.assertEqual(ids, ["Earth", "STEREO-A", "SolO", "PSP", "BepiColombo"])

        res_weak = compute_solar_mach_connectivity(
            400.0,
            reference_time=now,
            active_regions_disc=[{"region": "4590", "location": "N10E60", "lon_deg": -60.0}],
        )
        self.assertEqual(res_weak["earth_sep_connectivity"], "WEAKLY_CONNECTED")

        res_none = compute_solar_mach_connectivity(None, reference_time=now)
        self.assertEqual(res_none["earth_sep_connectivity"], "NO_ACTIVE_SOURCE")
        self.assertEqual(res_none["v_sw_source"], "nominal_400")

    def test_credits_and_context_only_invariants(self) -> None:
        self.assertIn("Gieseler", SOLAR_MACH_CREDITS["authors"])
        self.assertEqual(SOLAR_MACH_CREDITS["doi"], "10.3389/fspas.2022.1058810")
        self.assertEqual(SOLAR_MACH_CREDITS["license"], "BSD-3-Clause")
        self.assertIn("heliopython.org/pyhc-docs", SOLAR_MACH_CREDITS["ecosystem"])
