import unittest

from tests import conftest  # noqa: F401
from solar_mission_control.processing.finite_numbers import as_bool, as_float, as_int, is_finite_number
from solar_mission_control.processing.normalization import get_key, normalise_swpc_product
from solar_mission_control.processing.timestamps import parse_http_datetime, parse_utc_timestamp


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
