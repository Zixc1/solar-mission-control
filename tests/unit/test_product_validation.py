import unittest

from tests import conftest  # noqa: F401
from solar_mission_control.domain.enums import ProductStatus, TransportStatus
from solar_mission_control.providers.donki.schemas import validate_donki_list
from solar_mission_control.providers.noaa.goes_xray import parse_goes_xray_payload
from solar_mission_control.transport.fetch_result import FetchResult


class TestProductValidation(unittest.TestCase):
    def test_http_200_error_object_rejected_as_invalid_schema(self):
        fetch = FetchResult(
            url="https://api.nasa.gov/DONKI/FLR",
            status=TransportStatus.OK,
            http_status=200,
            data={"error": {"code": "OVER_RATE_LIMIT"}},
        )
        ok, rows, err = validate_donki_list(fetch.data, "FLR")
        self.assertFalse(ok)
        self.assertEqual(rows, [])
        self.assertIn("OVER_RATE_LIMIT", err or "")

        xr = parse_goes_xray_payload(fetch)
        self.assertEqual(xr.product_status, ProductStatus.INVALID_SCHEMA)
