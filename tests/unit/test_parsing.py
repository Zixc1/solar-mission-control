import unittest
from datetime import datetime, timedelta, timezone

from tests import conftest  # noqa: F401
from solar_mission_control.domain.enums import TransportStatus
from solar_mission_control.domain.solar_events import CME
from solar_mission_control.processing.finite_numbers import as_bool, as_float, as_int, is_finite_number
from solar_mission_control.processing.normalization import get_key, normalise_swpc_product
from solar_mission_control.processing.timestamps import parse_http_datetime, parse_utc_timestamp
from solar_mission_control.providers.donki.parsers import parse_mpc, parse_rbe
from solar_mission_control.providers.noaa.active_regions import parse_active_regions_payload
from solar_mission_control.providers.noaa.alerts import classify_swpc_alerts
from solar_mission_control.providers.noaa.f107 import parse_f107_cycle_payload
from solar_mission_control.providers.stereo.geometry import (
    deproject_cme_stereoscopic,
    estimate_cme_geometry_speed,
    estimate_stereo_a_separation_deg,
)
from solar_mission_control.transport.fetch_result import FetchResult


class TestParsing(unittest.TestCase):
    def test_strict_boolean_parsing(self):
        self.assertIs(as_bool("false"), False)
        self.assertIs(as_bool("0"), False)
        self.assertIs(as_bool("true"), True)
        self.assertIs(as_bool("yes"), True)

    def test_finite_numbers_and_swpc_normalisation(self):
        self.assertFalse(is_finite_number(True))
        self.assertFalse(is_finite_number(float("nan")))
        self.assertFalse(is_finite_number(float("inf")))
        self.assertTrue(is_finite_number(-42.5))
        self.assertEqual(as_int("12.6"), 13)
        self.assertTrue(as_float("abc") != as_float("abc"))  # NaN

        rows = normalise_swpc_product([["time_tag", "Kp"], ["2026-05-10 12:00:00", "4.33"]])
        self.assertEqual(len(rows), 1)
        self.assertEqual(get_key(rows[0], "kp"), "4.33")

    def test_utc_and_http_timestamps(self):
        dt = parse_utc_timestamp("2026-05-10T12:00:00Z")
        self.assertIsNotNone(dt)
        self.assertEqual(dt.tzinfo.utcoffset(dt).total_seconds(), 0)
        http_iso = parse_http_datetime("Sun, 10 May 2026 12:00:00 GMT")
        self.assertTrue(http_iso.startswith("2026-05-10T12:00:00"))
        self.assertIsNone(parse_http_datetime(None))

    def test_mpc_rbe_alerts_f107_cycle_active_regions_and_stereo_geometry(self):
        mpcs = parse_mpc([{"mpcID": "MPC-1", "eventTime": "2026-05-10T11:00Z", "instruments": [{"displayName": "GOES"}]}])
        rbes = parse_rbe([{"rbeID": "RBE-1", "eventTime": "2026-05-10T11:10Z"}])
        self.assertEqual(mpcs[0].mpc_id, "MPC-1")
        self.assertEqual(rbes[0].rbe_id, "RBE-1")

        now = datetime(2026, 5, 10, 12, 0, tzinfo=timezone.utc)
        cls_alerts = classify_swpc_alerts([
            {"product_id": "A1", "issue_datetime": (now - timedelta(hours=1)).isoformat(), "message": "WARNING: Geomagnetic K-index of 5"},
            {"product_id": "A2", "issue_datetime": (now - timedelta(hours=1)).isoformat(), "message": "CANCEL WATCH: Geomagnetic"},
            {"product_id": "A3", "issue_datetime": (now - timedelta(hours=1)).isoformat(), "message": "SUMMARY: X-ray Event"},
            {"product_id": "A4", "issue_datetime": (now - timedelta(hours=12)).isoformat(), "message": "WARNING: Geomagnetic K-index of 4"},
            {"product_id": "A5", "issue_datetime": (now - timedelta(hours=4)).isoformat(), "message": "WARNING: Geomagnetic K-index of 4 Valid To: 2026 May 10 1000 UTC"},
            {"product_id": "A6", "issue_datetime": (now - timedelta(hours=2)).isoformat(), "message": "WARNING: Geomagnetic K-index of 4 Valid To: 2026 May 10 1600 UTC"},
        ], reference_time=now)
        self.assertEqual(cls_alerts["active_count"], 2)
        self.assertEqual([a["product_id"] for a in cls_alerts["active"]], ["A1", "A6"])

        f_rows = [{"time-tag": f"2025-{m:02d}", "f10.7": 150.0 + m} for m in range(1, 13)] + [{"time-tag": "2026-01", "f10.7": 165.0}, {"time-tag": "2026-02", "f10.7": 170.0}]
        cyc = parse_f107_cycle_payload(FetchResult(url="https://example.org/f107_cycle", status=TransportStatus.OK, data=f_rows))
        self.assertEqual(len(cyc.records), 14)
        self.assertIsNotNone(cyc.records[6]["smoothed_13m"])

        ar_res = parse_active_regions_payload(FetchResult(
            url="https://example.org/ar",
            status=TransportStatus.OK,
            data=[{"region": 4100, "observed_date": "2026-05-10", "mag_class": "Beta-Gamma-Delta", "area": 420, "c_flare_probability": 75, "m_flare_probability": 45, "x_flare_probability": 10}],
        ))
        self.assertEqual(ar_res.records[0]["complexity"], "HIGH (delta-bearing)")
        self.assertEqual(ar_res.records[0]["c_flare_probability"], 75.0)

        sep = estimate_stereo_a_separation_deg(now)
        self.assertTrue(-180.0 <= sep <= 180.0)
        cme = CME("cme-1", now - timedelta(hours=12), speed_kms=900.0, longitude_deg=10.0, half_angle_deg=45.0, is_earth_directed=True)
        geom = estimate_cme_geometry_speed(cme)
        self.assertIsNotNone(geom)
        self.assertGreaterEqual(geom["geometry_speed_estimate_kms"], 900.0)
        deproj = deproject_cme_stereoscopic(cme)
        self.assertIsNotNone(deproj)
        self.assertEqual(deproj["v_3d_deprojected_kms"], geom["geometry_speed_estimate_kms"])

    def test_goes_xray_and_protons_fail_over_to_secondary_and_mark_zero_flux_invalid(self) -> None:
        from datetime import datetime, timedelta, timezone
        from solar_mission_control.config.models import RiskConfig
        from solar_mission_control.domain.enums import ProductStatus, QualityStatus, TransportStatus
        from solar_mission_control.processing.quality_assessment import build_measurements
        from solar_mission_control.providers.noaa.endpoints import NOAA_ENDPOINTS
        from solar_mission_control.providers.noaa.goes_protons import fetch_goes_protons
        from solar_mission_control.providers.noaa.goes_xray import fetch_goes_xray
        from solar_mission_control.transport.fetch_result import FetchResult

        now = datetime(2026, 12, 5, 14, 45, tzinfo=timezone.utc)
        fresh_ts = (now - timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
        stale_ts = (now - timedelta(hours=4)).strftime("%Y-%m-%dT%H:%M:%SZ")

        class _FakeClient:
            def __init__(self, responses):
                self.responses = responses
                self.calls = []

            def fetch_json(self, url, provider="", product=""):
                self.calls.append(url)
                return FetchResult(
                    url=url,
                    status=TransportStatus.OK,
                    http_status=200,
                    data=self.responses[url],
                    retrieved_at=now.isoformat(),
                )

        # 1. X-ray primary (GOES-18) in eclipse (flux=0.0) -> fails over to secondary (GOES-19)
        xray_client = _FakeClient({
            NOAA_ENDPOINTS["goes_xray"]: [{"time_tag": fresh_ts, "satellite": 18, "energy": "0.1-0.8nm", "flux": 0.0}],
            NOAA_ENDPOINTS["goes_xray_secondary"]: [{"time_tag": fresh_ts, "satellite": 19, "energy": "0.1-0.8nm", "flux": 6.0e-7}],
        })
        xr_res = fetch_goes_xray(xray_client, reference_time=now)
        self.assertEqual(xr_res.product_status, ProductStatus.VALID)
        self.assertEqual(xr_res.records[-1].satellite, "19")
        self.assertAlmostEqual(xr_res.records[-1].flux_long, 6.0e-7)
        self.assertEqual(len(xray_client.calls), 2)

        # Healthy primary makes only 1 call
        healthy_xr = _FakeClient({
            NOAA_ENDPOINTS["goes_xray"]: [{"time_tag": fresh_ts, "satellite": 19, "energy": "0.1-0.8nm", "flux": 5.5e-7}],
        })
        xr_ok = fetch_goes_xray(healthy_xr, reference_time=now)
        self.assertEqual(len(healthy_xr.calls), 1)
        self.assertEqual(xr_ok.records[-1].satellite, "19")

        # 2. Protons primary stale (4h) -> fails over to fresh secondary (GOES-19)
        pr_client = _FakeClient({
            NOAA_ENDPOINTS["goes_protons"]: [{"time_tag": stale_ts, "satellite": 18, "energy": ">=10 MeV", "flux": 0.24}],
            NOAA_ENDPOINTS["goes_protons_secondary"]: [{"time_tag": fresh_ts, "satellite": 19, "energy": ">=10 MeV", "flux": 0.23}],
        })
        pr_res = fetch_goes_protons(pr_client, reference_time=now)
        self.assertEqual(pr_res.records[-1].satellite, "19")
        self.assertEqual(len(pr_client.calls), 2)

        # Both stale -> remains fail-closed (keeps primary, does not fabricate freshness)
        both_stale = _FakeClient({
            NOAA_ENDPOINTS["goes_protons"]: [{"time_tag": stale_ts, "satellite": 18, "energy": ">=10 MeV", "flux": 0.24}],
            NOAA_ENDPOINTS["goes_protons_secondary"]: [{"time_tag": stale_ts, "satellite": 19, "energy": ">=10 MeV", "flux": 0.23}],
        })
        pr_stale = fetch_goes_protons(both_stale, reference_time=now)
        self.assertEqual(pr_stale.records[-1].satellite, "18")

        # 3. Non-positive X-ray flux in build_measurements is marked INVALID with NON_POSITIVE_FLUX
        zero_xr = fetch_goes_xray(
            _FakeClient({
                NOAA_ENDPOINTS["goes_xray"]: [{"time_tag": fresh_ts, "satellite": 18, "energy": "0.1-0.8nm", "flux": 0.0}],
                NOAA_ENDPOINTS["goes_xray_secondary"]: [{"time_tag": fresh_ts, "satellite": 19, "energy": "0.1-0.8nm", "flux": 0.0}],
            }),
            reference_time=now,
        )
        meas = build_measurements(
            xray=zero_xr.records,
            protons=[],
            solar_wind=[],
            kp=[],
            dst=[],
            risk_cfg=RiskConfig(),
            reference_time=now,
        )
        self.assertEqual(meas["xray_flux"].quality_status, QualityStatus.INVALID.value)
        self.assertIn("NON_POSITIVE_FLUX", meas["xray_flux"].quality_flags)
