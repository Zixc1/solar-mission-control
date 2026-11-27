import unittest

from tests import conftest  # noqa: F401
from solar_mission_control.config.models import AppConfig
from solar_mission_control.processing.quality_assessment import assess_data_quality, build_measurements
from solar_mission_control.publication.snapshot_builder import build_report_snapshot
from solar_mission_control.reporting.html_report import render_html_dashboard
from solar_mission_control.risk.engine import RiskEngine


class TestUnavailableBrowserStates(unittest.TestCase):
    def test_disconnected_feeds_render_unavailable_never_green_nominal(self):
        cfg = AppConfig()
        meas = build_measurements(xray=[], protons=[], solar_wind=[], kp=[], dst=[], risk_cfg=cfg.risk)
        qual = assess_data_quality(meas, cfg.risk.required_components, donki_status="UNAVAILABLE")
        risk, outlook = RiskEngine(cfg.risk).assess(meas)
        snap = build_report_snapshot(run_id="run-down", config=cfg, measurements=meas, quality=qual, risk=risk, outlook=outlook)
        html_doc = render_html_dashboard(snap)
        self.assertIn('id="risk-hero" class="panel risk-hero status-unavailable"', html_doc)
        self.assertIn("N/A — assessment incomplete", html_doc)
        self.assertIn("Insufficient evidence", html_doc)
        self.assertNotIn('class="panel risk-hero status-nominal"', html_doc)
