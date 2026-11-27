import unittest
from datetime import datetime, timedelta, timezone

from tests import conftest  # noqa: F401
from solar_mission_control.config.models import RiskConfig
from solar_mission_control.domain.telemetry import DstObservation, KpObservation, ProtonData, SolarWindData, XRayData
from solar_mission_control.processing.quality_assessment import build_measurements
from solar_mission_control.risk.engine import RiskEngine


class TestRiskAvailability(unittest.TestCase):
    def test_dst_context_only_and_missing_required_makes_score_none(self):
        now = datetime(2026, 5, 10, 12, 0, tzinfo=timezone.utc)
        cfg = RiskConfig()
        # Missing Dst alone -> score MUST still be available!
        meas = build_measurements(
            xray=[XRayData(now - timedelta(minutes=2), 1e-7, 1e-6)],
            protons=[ProtonData(now - timedelta(minutes=2), 0.5, 0.1, 0.05)],
            solar_wind=[SolarWindData(now - timedelta(minutes=2), 420.0, 5.0, 1e5, -2.0, 5.0, source="DSCOVR", active=True)],
            kp=[KpObservation(now - timedelta(hours=1), 2.0)],
            dst=[],
            risk_cfg=cfg,
            reference_time=now,
        )
        risk, _ = RiskEngine(cfg).assess(meas)
        self.assertTrue(risk.available)
        self.assertIsNotNone(risk.score)
        self.assertEqual(risk.component_assessments["dst"].status, "UNAVAILABLE")

        # Missing required X-ray -> overall score MUST be None, level UNAVAILABLE (never 0)
        meas2 = build_measurements(
            xray=[],
            protons=[ProtonData(now - timedelta(minutes=2), 0.5, 0.1, 0.05)],
            solar_wind=[SolarWindData(now - timedelta(minutes=2), 420.0, 5.0, 1e5, -2.0, 5.0, source="DSCOVR", active=True)],
            kp=[KpObservation(now - timedelta(hours=1), 2.0)],
            dst=[DstObservation(now - timedelta(minutes=10), -10.0)],
            risk_cfg=cfg,
            reference_time=now,
        )
        risk2, _ = RiskEngine(cfg).assess(meas2)
        self.assertFalse(risk2.available)
        self.assertIsNone(risk2.score)
        self.assertEqual(risk2.level, "UNAVAILABLE")
        self.assertIn("xray", risk2.missing_components)

    def test_rtsw_per_channel_latest_finite_and_kp_7h_freshness_window(self):
        from solar_mission_control.processing.finite_numbers import MISSING

        now = datetime(2026, 5, 10, 12, 0, tzinfo=timezone.utc)
        cfg = RiskConfig()
        # Newer mag-only row must not mark older plasma speed/density INVALID
        sw_split = [
            SolarWindData(now - timedelta(minutes=2), 450.0, 6.0, 1e5, MISSING, MISSING, source="SOLAR-1", active=True),
            SolarWindData(now - timedelta(minutes=1), MISSING, MISSING, MISSING, -3.5, 7.0, source="SOLAR-1", active=True),
        ]
        meas = build_measurements(
            xray=[XRayData(now - timedelta(minutes=2), 1e-7, 1e-6)],
            protons=[ProtonData(now - timedelta(minutes=2), 0.5, 0.1, 0.05)],
            solar_wind=sw_split,
            kp=[KpObservation(now - timedelta(hours=5, minutes=30), 2.3)],
            dst=[DstObservation(now - timedelta(hours=1), -10.0)],
            risk_cfg=cfg,
            reference_time=now,
        )
        self.assertEqual(meas["solar_wind_speed"].quality_status, "VALID")
        self.assertEqual(meas["solar_wind_speed"].value, 450.0)
        self.assertEqual(meas["imf_bz"].quality_status, "VALID")
        self.assertEqual(meas["kp"].quality_status, "VALID")
        risk, _ = RiskEngine(cfg).assess(meas)
        self.assertTrue(risk.available)
        self.assertIsNotNone(risk.score)

        # True plasma outage (all speed values non-finite) -> INVALID & UNAVAILABLE
        sw_broken = [
            SolarWindData(now - timedelta(minutes=1), MISSING, MISSING, MISSING, -3.5, 7.0, source="SOLAR-1", active=True),
        ]
        meas_broken = build_measurements(
            xray=[XRayData(now - timedelta(minutes=2), 1e-7, 1e-6)],
            protons=[ProtonData(now - timedelta(minutes=2), 0.5, 0.1, 0.05)],
            solar_wind=sw_broken,
            kp=[KpObservation(now - timedelta(hours=8), 2.3)],
            dst=[],
            risk_cfg=cfg,
            reference_time=now,
        )
        self.assertEqual(meas_broken["solar_wind_speed"].quality_status, "INVALID")
        self.assertIn("NON_FINITE", meas_broken["solar_wind_speed"].quality_flags)
        self.assertEqual(meas_broken["kp"].quality_status, "STALE")
        risk_broken, _ = RiskEngine(cfg).assess(meas_broken)
        self.assertFalse(risk_broken.available)
        self.assertEqual(risk_broken.level, "UNAVAILABLE")
