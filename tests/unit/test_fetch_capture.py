import asyncio
import unittest

from tests import conftest  # noqa: F401
from solar_mission_control.domain.enums import TransportStatus
from solar_mission_control.transport.capture_context import capture_fetch_results, record_fetch_result
from solar_mission_control.transport.fetch_result import FetchResult


class TestFetchCaptureContextVar(unittest.TestCase):
    def test_concurrent_asyncio_tasks_isolate_captures(self):
        async def _worker(tag: str) -> list[str]:
            with capture_fetch_results() as cap:
                record_fetch_result(FetchResult(url=f"https://ex/{tag}/1", status=TransportStatus.OK, product=tag))
                await asyncio.sleep(0.02)
                record_fetch_result(FetchResult(url=f"https://ex/{tag}/2", status=TransportStatus.OK, product=tag))
                return [r.product for r in cap.results]

        async def _run():
            return await asyncio.gather(_worker("alpha"), _worker("beta"))

        a, b = asyncio.run(_run())
        self.assertEqual(a, ["alpha", "alpha"])
        self.assertEqual(b, ["beta", "beta"])
