import unittest

from tests import conftest  # noqa: F401
from solar_mission_control.config.models import AppConfig
from solar_mission_control.processing.quality_assessment import assess_data_quality, build_measurements
from solar_mission_control.publication.snapshot_builder import build_report_snapshot
from solar_mission_control.reporting.html_report import render_html_dashboard
from solar_mission_control.risk.engine import RiskEngine


class TestLiveUpdatesUI(unittest.TestCase):
    def test_dashboard_includes_sse_client_and_live_timestamp_badges(self):
        cfg = AppConfig()
        meas = build_measurements(xray=[], protons=[], solar_wind=[], kp=[], dst=[], risk_cfg=cfg.risk)
        qual = assess_data_quality(meas, cfg.risk.required_components)
        risk, outlook = RiskEngine(cfg.risk).assess(meas)
        snap = build_report_snapshot(run_id="run-sse", config=cfg, measurements=meas, quality=qual, risk=risk, outlook=outlook)
        html_doc = render_html_dashboard(snap)
        self.assertIn('id="sse-connection-badge"', html_doc)
        self.assertIn('id="meta-last-event"', html_doc)
        self.assertIn("/static/js/sse_client.js", html_doc)
        js = (conftest.SRC_DIR / "solar_mission_control" / "assets" / "static" / "js" / "sse_client.js").read_text(encoding="utf-8")
        self.assertIn('new EventSource("/events")', js)
