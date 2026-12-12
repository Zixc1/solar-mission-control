import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image
import numpy as np

from tests import conftest  # noqa: F401
from solar_mission_control.config.models import RiskConfig
from solar_mission_control.domain.enums import TransportStatus
from solar_mission_control.domain.telemetry import KpObservation, SolarWindData
from solar_mission_control.providers.noaa.goes_electrons import fetch_goes_electrons, parse_goes_electrons_payload
from solar_mission_control.providers.sunpy.coronagraph_composite import apply_nrgf, build_lasco_c2_c3_composite_plate
from solar_mission_control.science.operational_context import (
    build_active_region_disc_data,
    build_forecast_vs_observed_audit,
    build_operational_read,
    compute_moon_phase,
    parse_heliographic_location,
    summarize_geo_electrons,
    summarize_quiet_day_context,
)
from solar_mission_control.science.physics_nowcast import build_physics_nowcast_advisory
from solar_mission_control.transport.fetch_result import FetchResult


class _FakeClient:
    def __init__(self, payloads):
        self.payloads = payloads

    def fetch_json(self, url, provider="", product=""):
        for key, data in self.payloads.items():
            if key in url:
                return FetchResult(url=url, status=TransportStatus.OK, http_status=200, data=data)
        return FetchResult(url=url, status=TransportStatus.HTTP_ERROR, http_status=404, data=None, error="not found")


class TestRoadmapFeatures(unittest.TestCase):
    def test_goes_electrons_parse_and_failover(self):
        now = datetime(2026, 12, 11, 18, 0, tzinfo=timezone.utc)
        stale_t = (now - timedelta(hours=3)).isoformat()
        fresh_t = (now - timedelta(minutes=5)).isoformat()
        client = _FakeClient({
            "primary": [{"time_tag": stale_t, "satellite": 19, "energy": ">=2 MeV", "flux": 400.0}],
            "secondary": [{"time_tag": fresh_t, "satellite": 18, "energy": ">=2 MeV", "flux": 2270.0}],
        })
        res = fetch_goes_electrons(client, reference_time=now)
        self.assertEqual(res.records[-1]["satellite"], "18")
        self.assertEqual(res.records[-1]["flux_2mev"], 2270.0)

        nan_fetch = FetchResult(
            url="https://example.test/e",
            status=TransportStatus.OK,
            http_status=200,
            data=[{"time_tag": fresh_t, "satellite": 19, "energy": ">=2 MeV", "flux": None}],
        )
        nan_res = parse_goes_electrons_payload(nan_fetch)
        self.assertEqual(nan_res.records, [])

    def test_moon_ar_disc_geo_electrons_audit_and_op_read(self):
        now = datetime(2026, 12, 11, 18, 0, tzinfo=timezone.utc)
        moon = compute_moon_phase(now)
        self.assertIn("phase_name", moon)
        self.assertGreaterEqual(moon["illumination_pct"], 0)
        self.assertLessEqual(moon["illumination_pct"], 100)

        self.assertEqual(parse_heliographic_location("S11W19"), (-11.0, 19.0))
        self.assertEqual(parse_heliographic_location("N08E45"), (8.0, -45.0))
        self.assertIsNone(parse_heliographic_location("BAD"))

        ar_disc = build_active_region_disc_data([
            {"region": 4587, "location": "S03W60", "area": 280, "mag_class": "BG", "complexity": "ELEVATED", "m_flare_probability": 25},
        ])
        self.assertEqual(len(ar_disc), 1)
        self.assertIn("West Limb", ar_disc[0]["limb_geometry"])

        geo_el = summarize_geo_electrons(
            [{"timestamp": (now - timedelta(minutes=5)).isoformat(), "flux_2mev": 2270.0, "satellite": "19"}],
            now,
        )
        self.assertTrue(geo_el["charging_watch"])
        self.assertEqual(geo_el["charging_level"], "ELEVATED")

        sw = [SolarWindData(now - timedelta(minutes=5), 450.0, 4.0, 1e5, -3.0, 6.0, by=1.0, source="IMAP", active=False)]
        phys = build_physics_nowcast_advisory(
            sw,
            coupling={"polar_cap_potential_kv": 55.0, "akasofu_epsilon_gw": 120.0},
            magnetopause={"standoff_re": 10.5, "geosynchronous_compression": False},
            shock={"detected": False},
            auroral={"equatorward_geomag_lat_deg": 62.0},
            electron_2mev_pfu=2270.0,
            reference_time=now,
        )
        self.assertEqual(phys["asset_watches"]["geo_satellites"]["status"], "WATCH")
        self.assertIn("dielectric charging", phys["asset_watches"]["geo_satellites"]["note"])

        quiet = summarize_quiet_day_context(
            {"flares": [{"class_type": "M1.2", "peak_time": (now - timedelta(days=1)).isoformat(), "active_region": 4587}], "storms": []},
            1.2e-6,
            now,
        )
        self.assertEqual(quiet["hf_d_layer_status"], "NORMAL")
        self.assertEqual(quiet["last_m_or_x_flare"]["class_type"], "M1.2")

        audit = build_forecast_vs_observed_audit(
            [KpObservation(now - timedelta(hours=2), 2.3)],
            [],
            [{"c_class_1_day": 70, "m_flare_1_day": 15, "x_class_1_day": 1}],
            {"flares": []},
            now,
        )
        self.assertTrue(audit["available"])
        self.assertEqual(audit["observed_kp_24h_max"], 2.3)

        op = build_operational_read(
            measurements={},
            l1_source="IMAP",
            l1_reason="swpc_active_missing_mag_failover:IMAP",
            ar_disc=ar_disc,
            physics_nowcast=phys,
            cme_arrivals=[],
            geo_electrons=geo_el,
            swpc_alerts_active=[],
            risk=type("R", (), {"available": True, "level": "NOMINAL", "score": 16.0})(),
        )
        self.assertIn("IMAP", op["headline"])
        self.assertGreaterEqual(len(op["bullets"]), 3)

    def test_nrgf_and_lasco_c2_c3_composite_pure_numpy(self):
        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td)
            c2_path = out_dir / "c2.jpg"
            c3_path = out_dir / "c3.jpg"
            arr = np.full((128, 128), 90, dtype=np.uint8)
            arr[40:88, 40:88] = 170
            Image.fromarray(arr, mode="L").save(c2_path)
            Image.fromarray(arr, mode="L").save(c3_path)

            nrgf = apply_nrgf(arr.astype(np.float32), 64.0, 64.0, 12.0, 60.0)
            self.assertEqual(nrgf.shape, arr.shape)
            plate = build_lasco_c2_c3_composite_plate(c2_path, c3_path, out_dir, "2026-12-11T18:00:00Z")
            self.assertIsNotNone(plate)
            self.assertEqual(plate["key"], "lasco_c2_c3_composite")
            self.assertTrue((out_dir / "lasco_c2_c3_composite.png").is_file())

    def test_lasco_running_diff_rejects_truncated_black_bottom_frame(self) -> None:
        import numpy as np
        from solar_mission_control.providers.sunpy.coronagraph_composite import _is_valid_coronagraph_frame

        good = np.full((128, 128), 60.0, dtype=np.float32)
        good[80:110, 40:90] = 140.0
        self.assertTrue(_is_valid_coronagraph_frame(good))

        truncated = np.zeros((128, 128), dtype=np.float32)
        truncated[:16, :] = 120.0
        self.assertFalse(_is_valid_coronagraph_frame(truncated))
