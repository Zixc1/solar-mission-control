import unittest
from datetime import datetime, timedelta, timezone

from tests import conftest  # noqa: F401
from solar_mission_control.config.models import RiskConfig
from solar_mission_control.domain.telemetry import ProtonData, SolarWindData, XRayData
from solar_mission_control.providers.psp.wispr import check_wispr_context
from solar_mission_control.risk.timeline import build_risk_timeline


class TestV58Regressions(unittest.TestCase):
    def test_timeline_keeps_missing_components_none_and_wispr_respects_flag(self):
        now = datetime(2026, 5, 10, 12, 0, tzinfo=timezone.utc)
        # Missing Kp -> timeline entries MUST have overall_risk=None and partial=True
        tl = build_risk_timeline(
            xray=[XRayData(now, 1e-7, 1e-6)],
            protons=[ProtonData(now, 0.3, 0.1, 0.05)],
            solar_wind=[SolarWindData(now, 420.0, 5.0, 1e5, -2.0, 5.0, source="DSCOVR", active=True)],
            kp=[],
            risk_cfg=RiskConfig(),
        )
        self.assertEqual(len(tl), 1)
        self.assertTrue(tl[0]["partial"])
        self.assertIsNone(tl[0]["overall_risk"])
        self.assertIn("geomagnetic", tl[0]["missing_components"])

        w = check_wispr_context(enable_wispr=False, local_fits_path="/some/file.fits")
        self.assertFalse(w.enabled)
        self.assertFalse(w.available)
