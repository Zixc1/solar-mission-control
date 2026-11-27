import unittest

from tests import conftest  # noqa: F401
from solar_mission_control.replay.scenarios import run_scenario


class TestProviderOutage(unittest.TestCase):
    def test_stale_inputs_and_donki_outage_scenarios(self):
        donki_out = run_scenario("donki_outage")
        dh = donki_out["extra"]["donki_health"]
        self.assertEqual(dh["status"], "UNAVAILABLE")
        self.assertTrue(dh["all_core_failed"])

        stale_out = run_scenario("stale_required_inputs")
        risk = stale_out["replay"]["assessment"]["risk"]
        self.assertFalse(risk["available"])
        self.assertIsNone(risk["score"])
        self.assertEqual(risk["level"], "UNAVAILABLE")
