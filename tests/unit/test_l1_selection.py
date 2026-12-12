import unittest
from datetime import datetime, timedelta, timezone

from tests import conftest  # noqa: F401
from solar_mission_control.config.models import RiskConfig
from solar_mission_control.domain.telemetry import KpObservation, ProtonData, SolarWindData, XRayData
from solar_mission_control.processing.finite_numbers import MISSING, is_finite_number
from solar_mission_control.processing.l1_selection import select_nowcast_l1_source, select_observation_series
from solar_mission_control.processing.l1_validation import validate_l1_fleet
from solar_mission_control.processing.quality_assessment import build_measurements
from solar_mission_control.providers.noaa.rtsw import parse_rtsw_payloads
from solar_mission_control.risk.engine import RiskEngine
from solar_mission_control.science.physics_nowcast import compute_newell_driving_family
from solar_mission_control.transport.fetch_result import FetchResult
from solar_mission_control.domain.enums import TransportStatus


class TestL1Selection(unittest.TestCase):
    def test_divergence_and_nowcast_source_propagation(self):
        now = datetime(2026, 5, 10, 12, 0, tzinfo=timezone.utc)
        samples = [
            SolarWindData(now - timedelta(minutes=10), 400.0, 5.0, 1e5, 1.0, 4.0, source="DSCOVR", active=True),
            SolarWindData(now - timedelta(minutes=2), 680.0, 12.0, 2e5, -15.0, 18.0, source="ACE", active=False),
        ]
        val = validate_l1_fleet(samples, window_minutes=30, reference_time=now)
        self.assertTrue(val.divergence_detected)
        self.assertEqual(val.fleet_status, "DIVERGENCE_DETECTED")
        self.assertEqual(val.recommended_source, "ACE")
        sel = select_nowcast_l1_source(val)
        self.assertEqual(sel.selected_source, "ACE")

    def test_rtsw_merges_subminute_offset_channels_for_imap(self):
        now = datetime(2026, 12, 11, 16, 15, tzinfo=timezone.utc)
        plasma_rows = [
            {
                "time_tag": (now - timedelta(minutes=m)).strftime("%Y-%m-%dT%H:%M:11"),
                "source": "IMAP",
                "proton_speed": 428.0 + m,
                "proton_density": 3.2,
                "proton_temperature": 95000.0,
                "active": False,
            }
            for m in range(1, 20)
        ]
        mag_rows = [
            {
                "time_tag": (now - timedelta(minutes=m)).strftime("%Y-%m-%dT%H:%M:01"),
                "source": "IMAP",
                "bx_gsm": 2.1,
                "by_gsm": -3.4,
                "bz_gsm": -2.5,
                "bt": 6.4,
                "active": False,
            }
            for m in range(1, 20)
        ]
        p_fetch = FetchResult(url="https://example.test/plasma", status=TransportStatus.OK, http_status=200, data=plasma_rows)
        m_fetch = FetchResult(url="https://example.test/mag", status=TransportStatus.OK, http_status=200, data=mag_rows)
        res = parse_rtsw_payloads(p_fetch, m_fetch)
        self.assertEqual(len(res.records), 19)
        self.assertTrue(all(is_finite_number(r.speed) and is_finite_number(r.bz) for r in res.records))
        newell = compute_newell_driving_family(res.records, reference_time=now)
        self.assertTrue(newell["available"])
        self.assertIsNotNone(newell["avg_5m"])
        self.assertIsNotNone(newell["avg_15m"])
        self.assertIsNotNone(newell["avg_60m"])

        # Real-time L1 downlink latency (~8 min behind wall clock) should still yield a 5m average
        late_ref = res.records[-1].timestamp + timedelta(minutes=8)
        newell_lag = compute_newell_driving_family(res.records, reference_time=late_ref)
        self.assertTrue(newell_lag["available"])
        self.assertIsNotNone(newell_lag["avg_5m"])
        self.assertIsNotNone(newell_lag["avg_15m"])

    def test_active_missing_mag_fails_over_to_complete_standby(self):
        now = datetime(2026, 12, 11, 16, 15, tzinfo=timezone.utc)
        cfg = RiskConfig()
        samples = [
            SolarWindData(now - timedelta(minutes=90), 430.0, 2.5, 9e4, -2.6, 6.4, source="SOLAR-1", active=True),
            SolarWindData(now - timedelta(minutes=2), 441.0, 2.4, 9e4, MISSING, MISSING, source="SOLAR-1", active=True),
            SolarWindData(now - timedelta(minutes=2), 428.0, 3.0, 9e4, -1.8, 5.9, by=-2.0, source="IMAP", active=False),
            SolarWindData(now - timedelta(minutes=3), 450.0, 3.1, 9e4, 3.2, 6.6, by=1.5, source="ACE", active=False),
        ]
        val = validate_l1_fleet(samples, window_minutes=30, reference_time=now)
        self.assertEqual(val.recommended_source, "IMAP")
        self.assertEqual(val.selection_reason, "active_source_missing_mag_failover")
        self.assertFalse(val.sources["SOLAR-1"].has_mag)
        self.assertTrue(val.sources["IMAP"].has_plasma and val.sources["IMAP"].has_mag)

        now_sel = select_nowcast_l1_source(val)
        self.assertEqual(now_sel.selected_source, "IMAP")

        obs_sw, obs_sel = select_observation_series(
            samples, val, policy="swpc_active", max_staleness_seconds=cfg.max_solar_wind_age_seconds, reference_time=now
        )
        self.assertEqual(obs_sel.selected_source, "IMAP")
        self.assertEqual(obs_sel.selection_reason, "swpc_active_missing_mag_failover:IMAP")
        self.assertTrue(all(r.source == "IMAP" for r in obs_sw))

        meas = build_measurements(
            xray=[XRayData(now - timedelta(minutes=2), 1e-7, 1e-6)],
            protons=[ProtonData(now - timedelta(minutes=2), 0.3, 0.1, 0.05)],
            solar_wind=obs_sw,
            kp=[KpObservation(now - timedelta(hours=1), 2.3)],
            dst=[],
            risk_cfg=cfg,
            reference_time=now,
        )
        self.assertEqual(meas["solar_wind_speed"].quality_status, "VALID")
        self.assertEqual(meas["imf_bz"].quality_status, "VALID")
        self.assertEqual(meas["imf_bz"].source, "IMAP")
        risk, _ = RiskEngine(cfg).assess(meas)
        self.assertTrue(risk.available)
        self.assertIsNotNone(risk.score)

    def test_split_instrument_l1_fallback_preserves_per_channel_provenance(self):
        now = datetime(2026, 12, 11, 16, 15, tzinfo=timezone.utc)
        cfg = RiskConfig()
        samples = [
            SolarWindData(now - timedelta(minutes=90), 430.0, 2.5, 9e4, -2.6, 6.4, source="SOLAR-1", active=True),
            SolarWindData(now - timedelta(minutes=2), 441.0, 2.4, 9e4, MISSING, MISSING, source="SOLAR-1", active=True),
            SolarWindData(now - timedelta(minutes=2), MISSING, MISSING, MISSING, -3.1, 6.8, by=2.0, source="ACE", active=False),
        ]
        val = validate_l1_fleet(samples, window_minutes=30, reference_time=now)
        obs_sw, obs_sel = select_observation_series(
            samples, val, policy="swpc_active", max_staleness_seconds=cfg.max_solar_wind_age_seconds, reference_time=now
        )
        self.assertEqual(obs_sel.selected_source, "SOLAR-1+ACE")
        self.assertEqual(obs_sel.selection_reason, "swpc_active_split_mag_failover:ACE")

        meas = build_measurements(
            xray=[XRayData(now - timedelta(minutes=2), 1e-7, 1e-6)],
            protons=[ProtonData(now - timedelta(minutes=2), 0.3, 0.1, 0.05)],
            solar_wind=obs_sw,
            kp=[KpObservation(now - timedelta(hours=1), 2.3)],
            dst=[],
            risk_cfg=cfg,
            reference_time=now,
        )
        self.assertEqual(meas["solar_wind_speed"].source, "SOLAR-1")
        self.assertEqual(meas["solar_wind_speed"].quality_status, "VALID")
        self.assertEqual(meas["imf_bz"].source, "ACE")
        self.assertEqual(meas["imf_bz"].quality_status, "VALID")

    def test_total_mag_outage_still_fails_closed(self):
        now = datetime(2026, 12, 11, 16, 15, tzinfo=timezone.utc)
        cfg = RiskConfig()
        samples = [
            SolarWindData(now - timedelta(minutes=90), 430.0, 2.5, 9e4, -2.6, 6.4, source="SOLAR-1", active=True),
            SolarWindData(now - timedelta(minutes=2), 441.0, 2.4, 9e4, MISSING, MISSING, source="SOLAR-1", active=True),
            SolarWindData(now - timedelta(minutes=2), 428.0, 3.0, 9e4, MISSING, MISSING, source="IMAP", active=False),
        ]
        val = validate_l1_fleet(samples, window_minutes=30, reference_time=now)
        obs_sw, obs_sel = select_observation_series(
            samples, val, policy="swpc_active", max_staleness_seconds=cfg.max_solar_wind_age_seconds, reference_time=now
        )
        self.assertEqual(obs_sel.selected_source, "SOLAR-1")
        meas = build_measurements(
            xray=[XRayData(now - timedelta(minutes=2), 1e-7, 1e-6)],
            protons=[ProtonData(now - timedelta(minutes=2), 0.3, 0.1, 0.05)],
            solar_wind=obs_sw,
            kp=[KpObservation(now - timedelta(hours=1), 2.3)],
            dst=[],
            risk_cfg=cfg,
            reference_time=now,
        )
        self.assertEqual(meas["imf_bz"].quality_status, "STALE")
        risk, _ = RiskEngine(cfg).assess(meas)
        self.assertFalse(risk.available)
        self.assertIsNone(risk.score)
