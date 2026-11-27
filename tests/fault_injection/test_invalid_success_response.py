import json
import unittest

from tests import conftest  # noqa: F401
from solar_mission_control.domain.enums import ProductStatus, TransportStatus
from solar_mission_control.providers.donki.schemas import validate_donki_list
from solar_mission_control.providers.noaa.goes_xray import parse_goes_xray_payload
from solar_mission_control.transport.fetch_result import FetchResult


class TestInvalidSuccessResponse(unittest.TestCase):
    def test_http_200_error_fixture_never_accepted_as_valid_product(self):
        raw = json.loads((conftest.FIXTURES_DIR / "malformed" / "donki_error_200.json").read_text(encoding="utf-8"))
        ok, rows, err = validate_donki_list(raw, "CME")
        self.assertFalse(ok)
        self.assertEqual(rows, [])
        self.assertIsNotNone(err)

        res = parse_goes_xray_payload(FetchResult(url="https://x.invalid", status=TransportStatus.OK, http_status=200, data=raw))
        self.assertEqual(res.product_status, ProductStatus.INVALID_SCHEMA)
