import math
import unittest

from tests import conftest  # noqa: F401
from solar_mission_control.domain.enums import TransportStatus
from solar_mission_control.providers.noaa.goes_protons import parse_goes_protons_payload
from solar_mission_control.providers.noaa.goes_xray import parse_goes_xray_payload
from solar_mission_control.reporting.formatting import format_number, format_percent
from solar_mission_control.risk.component_scores import flux_to_xray_class
from solar_mission_control.transport.fetch_result import FetchResult


class TestMissingValues(unittest.TestCase):
    def test_missing_goes_channels_stay_nan_not_zero(self):
        # Short X-ray channel present, long channel missing -> flux_long MUST be NaN
        xr_fetch = FetchResult(
            url="https://example.invalid/xray.json",
            status=TransportStatus.OK,
            http_status=200,
            data=[{"time_tag": "2026-05-10T12:00:00Z", "energy": "0.05-0.4nm", "flux": 3.5e-7}],
            retrieved_at="2026-05-10T12:00:05+00:00",
        )
        xr_res = parse_goes_xray_payload(xr_fetch)
        self.assertEqual(len(xr_res.records), 1)
        self.assertTrue(math.isnan(xr_res.records[0].flux_long))
        self.assertAlmostEqual(xr_res.records[0].flux_short, 3.5e-7)

        # >=50 MeV present, >=10 MeV missing -> flux_10mev MUST be NaN
        pr_fetch = FetchResult(
            url="https://example.invalid/protons.json",
            status=TransportStatus.OK,
            http_status=200,
            data=[{"time_tag": "2026-05-10T12:00:00Z", "energy": ">=50 MeV", "flux": 1.2}],
            retrieved_at="2026-05-10T12:00:05+00:00",
        )
        pr_res = parse_goes_protons_payload(pr_fetch)
        self.assertEqual(len(pr_res.records), 1)
        self.assertTrue(math.isnan(pr_res.records[0].flux_10mev))

    def test_nullable_formatting_and_xray_class(self):
        self.assertEqual(format_number(None), "N/A")
        self.assertEqual(format_number(float("nan")), "N/A")
        self.assertEqual(format_percent(None), "N/A")
        self.assertEqual(flux_to_xray_class(None), "N/A")
        self.assertEqual(flux_to_xray_class(0.0), "N/A")
        self.assertEqual(flux_to_xray_class(float("nan")), "N/A")
        self.assertEqual(flux_to_xray_class(2.0e-5), "M2.0")
