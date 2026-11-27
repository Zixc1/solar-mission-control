import unittest
from datetime import datetime, timedelta, timezone

from tests import conftest  # noqa: F401
from solar_mission_control.config.models import AppConfig
from solar_mission_control.domain.provenance import DespikeEdit
from solar_mission_control.domain.telemetry import SolarWindData
from solar_mission_control.processing.quality_assessment import assess_data_quality, build_measurements
from solar_mission_control.publication.snapshot_builder import build_report_snapshot
from solar_mission_control.reporting.html_report import render_html_dashboard
from solar_mission_control.risk.engine import RiskEngine


class TestProvenancePanelUI(unittest.TestCase):
    def test_provenance_panel_and_despike_flags_rendered(self):
        now = datetime(2026, 5, 10, 12, 0, tzinfo=timezone.utc)
        cfg = AppConfig()
        sw = [SolarWindData(now - timedelta(minutes=1), 430.0, 5.0, 1e5, -2.5, 5.0, source="ACE", active=True, retrieved_at=now.isoformat())]
        edits = [DespikeEdit("ACE", sw[0].timestamp.isoformat(), "bz", -12.0, -2.5)]
        meas = build_measurements(xray=[], protons=[], solar_wind=sw, kp=[], dst=[], risk_cfg=cfg.risk, despike_edits=edits, reference_time=now)
        qual = assess_data_quality(meas, cfg.risk.required_components)
        risk, outlook = RiskEngine(cfg.risk).assess(meas)
        snap = build_report_snapshot(run_id="run-prov", config=cfg, measurements=meas, quality=qual, risk=risk, outlook=outlook)
        html_doc = render_html_dashboard(snap)
        self.assertIn('id="provenance-panel"', html_doc)
        self.assertIn("DESPIKED:bz", html_doc)
        self.assertIn("Provenance &amp; Quality", html_doc)
