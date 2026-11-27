import unittest
from datetime import datetime, timezone
from unittest.mock import MagicMock

from tests import conftest  # noqa: F401
from solar_mission_control.core.clock import fixed_clock
from solar_mission_control.domain.enums import TransportStatus
from solar_mission_control.providers.donki.client import DonkiProvider
from solar_mission_control.transport.client import TransportClient


class TestCacheBeforeCooldown(unittest.TestCase):
    def test_cached_donki_survives_429_cooldown_and_outage_classified_correctly(self):
        client = TransportClient(sleep_fn=lambda _: None)
        with fixed_clock(datetime(2026, 5, 10, 12, 0, tzinfo=timezone.utc)):
            ok_resp = MagicMock(status_code=200, headers={"Last-Modified": "Sun, 10 May 2026 11:59:00 GMT"}, content=b"[]")
            ok_resp.json.return_value = []
            rate_resp = MagicMock(status_code=429, headers={}, content=b"")

            def _fake_get(url, params=None, timeout=None):
                if "FLR" in url:
                    return ok_resp
                return rate_resp

            client.session.get = _fake_get  # type: ignore[method-assign]
            donki = DonkiProvider(client)
            res = donki.fetch_products(endpoints=("FLR", "CME", "GST"))
            # FLR cached OK; CME 429 triggered cooldown; GST skipped
            self.assertEqual(res["FLR"].transport_status, TransportStatus.OK)
            self.assertEqual(res["CME"].transport_status, TransportStatus.RATE_LIMITED)
            self.assertEqual(res["GST"].transport_status, TransportStatus.COOLDOWN_SKIPPED)
            # Now second call for FLR must hit cache BEFORE cooldown check!
            flr_cached = donki.fetch_endpoint("FLR", "2026-05-03", "2026-05-10")
            self.assertEqual(flr_cached.transport_status, TransportStatus.CACHED)
            # And when FLR fails 429 directly -> CME & GST skipped -> all_core_failed=True
            client2 = TransportClient(sleep_fn=lambda _: None)
            client2.session.get = lambda *a, **k: rate_resp  # type: ignore[method-assign]
            d2 = DonkiProvider(client2)
            _ = d2.fetch_products(endpoints=("FLR", "CME", "GST"))
            self.assertTrue(d2.last_health.all_core_failed)
            self.assertEqual(d2.last_health.status, "UNAVAILABLE")
