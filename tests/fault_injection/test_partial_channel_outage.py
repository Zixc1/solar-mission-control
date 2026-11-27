import unittest

from tests import conftest  # noqa: F401
from solar_mission_control.replay.scenarios import run_scenario


class TestPartialChannelOutage(unittest.TestCase):
    def test_partial_goes_channels_keep_risk_unavailable_never_zero(self):
        out = run_scenario("goes_partial_channels")
        asm = out["replay"]["assessment"]
        self.assertIsNone(asm["measurements"]["xray_flux"]["value"])
        self.assertEqual(asm["measurements"]["xray_flux"]["quality_status"], "INVALID")
        self.assertIsNone(asm["risk"]["score"])
        self.assertEqual(asm["risk"]["level"], "UNAVAILABLE")
