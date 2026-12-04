import unittest
from html.parser import HTMLParser

from tests import conftest  # noqa: F401
from solar_mission_control.config.models import AppConfig
from solar_mission_control.processing.quality_assessment import assess_data_quality, build_measurements
from solar_mission_control.publication.snapshot_builder import build_report_snapshot
from solar_mission_control.reporting.html_report import render_html_dashboard
from solar_mission_control.risk.engine import RiskEngine


class _LandmarkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.roles = set()
        self.has_skip = False

    def handle_starttag(self, tag, attrs):
        attr_map = dict(attrs)
        if "role" in attr_map:
            self.roles.add(attr_map["role"])
        if attr_map.get("class") == "skip-link":
            self.has_skip = True


class TestAccessibility(unittest.TestCase):
    def test_landmarks_skip_link_and_distinct_view_sections_present(self):
        cfg = AppConfig()
        meas = build_measurements(xray=[], protons=[], solar_wind=[], kp=[], dst=[], risk_cfg=cfg.risk)
        qual = assess_data_quality(meas, cfg.risk.required_components)
        risk, outlook = RiskEngine(cfg.risk).assess(meas)
        snap = build_report_snapshot(run_id="run-a11y", config=cfg, measurements=meas, quality=qual, risk=risk, outlook=outlook)
        html_doc = render_html_dashboard(snap)
        p = _LandmarkParser()
        p.feed(html_doc)
        self.assertTrue(p.has_skip)
        self.assertTrue({"banner", "main", "contentinfo"}.issubset(p.roles))
        self.assertIn("1. Observed Conditions", html_doc)
        self.assertIn("2. Forecast Outlook", html_doc)
        self.assertIn("5. Experimental Diagnostics", html_doc)
        self.assertLess(html_doc.index('id="imagery-section"'), html_doc.index('id="experimental-diagnostics"'))
        self.assertLess(html_doc.index('id="experimental-diagnostics"'), html_doc.index('id="health-section"'))
        self.assertLess(html_doc.index('id="health-section"'), html_doc.index('id="full-report-section"'))
