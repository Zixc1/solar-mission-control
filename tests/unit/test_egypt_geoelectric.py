import math
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from tests import conftest  # noqa: F401
from solar_mission_control.providers.intermagnet.hapi import parse_hapi_xyz_csv
from solar_mission_control.science.egypt_geoelectric import (
    MU_0,
    assess_egypt_geoelectric,
    render_egypt_geoelectric_plate,
    wait_1d_impedance,
)


class TestEgyptGeoelectric(unittest.TestCase):
    def test_wait_1d_impedance_matches_uniform_halfspace(self):
        freqs = np.array([1.0e-4, 1.0e-3, 1.0e-2])
        rho = 100.0
        z_wait = wait_1d_impedance(freqs, [5_000.0, 15_000.0], [rho, rho, rho])
        z_exact = np.sqrt(1j * 2.0 * math.pi * freqs * MU_0 * rho)
        rel_err = np.max(np.abs(z_wait - z_exact) / np.abs(z_exact))
        self.assertLess(rel_err, 1e-6)

    def test_shield_exceeds_nile_delta_under_storm_signal(self):
        n = 180
        t = np.arange(n, dtype=np.float64)
        bx = 25000.0 + 45.0 * np.sin(2.0 * math.pi * t / 25.0)
        by = 2600.0 + 30.0 * np.cos(2.0 * math.pi * t / 18.0)
        now = datetime(2026, 12, 11, 20, 0, tzinfo=timezone.utc)
        ts = [(now - timedelta(minutes=n - i)).isoformat() for i in range(n)]

        res = assess_egypt_geoelectric({
            "available": True,
            "station_code": "IZN",
            "station_name": "Iznik, Turkey",
            "is_local_egypt": False,
            "latest_timestamp": ts[-1],
            "age_seconds": 120.0,
            "timestamps": ts,
            "bx_nt": bx.tolist(),
            "by_nt": by.tolist(),
        })
        self.assertTrue(res["available"])
        self.assertTrue(res["context_only"])
        self.assertTrue(res["excluded_from_risk"])
        shield = res["provinces"]["arabian_nubian_shield"]["peak_6h_e_mv_km"]
        delta = res["provinces"]["nile_delta"]["peak_6h_e_mv_km"]
        self.assertGreater(shield, delta)
        self.assertGreater(delta, 0.0)

    def test_hapi_csv_rejects_99999_fill_and_fail_closed(self):
        csv_txt = (
            "2026-12-11T19:50Z,25104.2,2625.2,40892.2\n"
            "2026-12-11T19:51Z,99999.0,99999.0,99999.0\n"
            "2026-12-11T19:52Z,25105.0,2626.0,40892.5\n"
        )
        ts, bx, by = parse_hapi_xyz_csv(csv_txt)
        self.assertEqual(len(ts), 2)
        self.assertEqual(bx, [25104.2, 25105.0])
        self.assertEqual(by, [2625.2, 2626.0])

        closed = assess_egypt_geoelectric({"available": False, "reason": "Offline"})
        self.assertFalse(closed["available"])
        self.assertTrue(closed["excluded_from_risk"])

    def test_render_egypt_geoelectric_plate_pure_numpy_pil(self):
        n = 60
        t = np.arange(n, dtype=np.float64)
        bx = 25000.0 + 35.0 * np.sin(2.0 * math.pi * t / 15.0)
        by = 2600.0 + 25.0 * np.cos(2.0 * math.pi * t / 12.0)
        now = datetime(2026, 12, 11, 20, 0, tzinfo=timezone.utc)
        ts = [(now - timedelta(minutes=n - i)).isoformat() for i in range(n)]
        res = assess_egypt_geoelectric({
            "available": True,
            "station_code": "IZN",
            "station_name": "Iznik, Turkey",
            "is_local_egypt": False,
            "latest_timestamp": ts[-1],
            "age_seconds": 120.0,
            "timestamps": ts,
            "bx_nt": bx.tolist(),
            "by_nt": by.tolist(),
        })
        with tempfile.TemporaryDirectory() as td:
            plate = render_egypt_geoelectric_plate(res, Path(td))
            self.assertIsNotNone(plate)
            self.assertEqual(plate["key"], "geoelectric_egypt")
            self.assertEqual(plate["category"], "terrestrial")
            out_png = Path(plate["staged_path"])
            self.assertTrue(out_png.is_file())
            self.assertTrue(out_png.read_bytes().startswith(b"\x89PNG"))
