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
            self.assertIn("2x-5x", plate["caption"])
            out_png = Path(plate["staged_path"])
            self.assertTrue(out_png.is_file())
            self.assertTrue(out_png.read_bytes().startswith(b"\x89PNG"))

    def test_parse_iaga2002_xyz_and_rejects_fill(self) -> None:
        from solar_mission_control.providers.intermagnet import parse_iaga2002_text

        sample = (
            " Format                 IAGA-2002                                    |\n"
            " IAGA CODE              MLT                                          |\n"
            " Reported               XYZF                                         |\n"
            "DATE       TIME         DOY     MLTX      MLTY      MLTZ      MLTF   |\n"
            "2026-12-11 00:00:00.000 345   30100.50   1800.20  32000.00  44000.00\n"
            "2026-12-11 00:01:00.000 345   99999.00   1801.00  32000.00  44000.00\n"
            "2026-12-11 00:02:00.000 345   30112.00  88888.00  32000.00  44000.00\n"
            "2026-12-11 00:03:00.000 345   30115.25   1805.75  32000.00  44000.00\n"
        )
        ts, bx, by, code = parse_iaga2002_text(sample)
        self.assertEqual(code, "MLT")
        self.assertEqual(len(ts), 2)
        self.assertAlmostEqual(bx[0], 30100.50)
        self.assertAlmostEqual(by[1], 1805.75)

    def test_edge_padded_solver_preserves_live_end_of_window_storm_and_interpolates_short_gaps(self) -> None:
        from datetime import datetime, timedelta, timezone
        from solar_mission_control.science.egypt_geoelectric import (
            assess_egypt_geoelectric,
            compute_1d_geoelectric_timeseries,
            regularize_1m_series,
        )

        n = 360
        t0 = datetime(2026, 12, 11, 0, 0, tzinfo=timezone.utc)
        ts_full = [(t0 + timedelta(minutes=i)).isoformat() for i in range(n)]
        t_idx = np.arange(n, dtype=float)
        # Storm peaking near the live end of the window (last 20 minutes)
        storm = 80.0 * np.exp(-((t_idx - 345.0) / 5.0) ** 2)
        bx_full = storm
        by_full = 0.5 * storm

        # Drop minutes 200..202 (3-minute gap <= max_gap_minutes=10)
        keep = [i for i in range(n) if i not in (200, 201, 202)]
        bx_reg, by_reg = regularize_1m_series(
            [ts_full[i] for i in keep],
            [float(bx_full[i]) for i in keep],
            [float(by_full[i]) for i in keep],
            max_gap_minutes=10,
        )
        self.assertEqual(len(bx_reg), n)
        self.assertTrue(np.all(np.isfinite(bx_reg)))

        _, _, emag = compute_1d_geoelectric_timeseries(
            bx_reg,
            by_reg,
            thicknesses_m=(10_000.0, 15_000.0, 15_000.0),
            resistivities_ohm_m=(800.0, 1500.0, 400.0, 60.0),
        )
        self.assertGreater(float(np.max(emag[-25:])), 20.0)

        res = assess_egypt_geoelectric({
            "available": True,
            "station_code": "MLT",
            "station_name": "Misallat, Egypt",
            "is_local_egypt": True,
            "latest_timestamp": ts_full[-1],
            "age_seconds": 60.0,
            "timestamps": [ts_full[i] for i in keep],
            "bx_nt": [float(bx_full[i]) for i in keep],
            "by_nt": [float(by_full[i]) for i in keep],
        })
        self.assertTrue(res["available"])
        self.assertEqual(res["sample_count"], n)
        self.assertIn("2x-5x", res["coastal_effect_note"])
