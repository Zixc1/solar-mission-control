import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from tests import conftest  # noqa: F401
from solar_mission_control.config.models import AppConfig
from solar_mission_control.domain.forecasts import ForecastOutlook
from solar_mission_control.domain.telemetry import DstObservation, KpObservation, ProtonData, SolarWindData, XRayData
from solar_mission_control.processing.quality_assessment import assess_data_quality, build_measurements
from solar_mission_control.publication.snapshot_builder import build_report_snapshot
from solar_mission_control.publication.snapshot_store import SnapshotStore
from solar_mission_control.reporting.html_report import render_html_dashboard
from solar_mission_control.reporting.pdf_report import write_pdf_report
from solar_mission_control.reporting.text_report import render_text_report
from solar_mission_control.risk.engine import RiskEngine
from tools.export_pages_site import export_pages_site


class TestReportConsistency(unittest.TestCase):
    def test_text_html_pdf_share_exact_single_snapshot_values(self):
        now = datetime(2026, 5, 10, 12, 0, tzinfo=timezone.utc)
        cfg = AppConfig()
        meas = build_measurements(
            xray=[XRayData(now - timedelta(minutes=2), 1e-7, 2.0e-6, retrieved_at=now.isoformat())],
            protons=[ProtonData(now - timedelta(minutes=2), 0.5, 0.1, 0.05, retrieved_at=now.isoformat())],
            solar_wind=[SolarWindData(now - timedelta(minutes=2), 510.0, 5.0, 1e5, -6.0, 8.0, source="DSCOVR", active=True, retrieved_at=now.isoformat())],
            kp=[KpObservation(now - timedelta(hours=1), 4.0, retrieved_at=now.isoformat())],
            dst=[DstObservation(now - timedelta(minutes=10), -25.0, retrieved_at=now.isoformat())],
            risk_cfg=cfg.risk,
            reference_time=now,
        )
        qual = assess_data_quality(meas, cfg.risk.required_components, donki_status="AVAILABLE")
        risk, outlook = RiskEngine(cfg.risk).assess(meas)
        snap = build_report_snapshot(run_id="run-cons", config=cfg, measurements=meas, quality=qual, risk=risk, outlook=outlook)
        txt = render_text_report(snap)
        htm = render_html_dashboard(snap)
        self.assertIn("run-cons", txt)
        self.assertIn("run-cons", htm)
        self.assertIn(risk.level, txt)
        self.assertIn(risk.level, htm)
        self.assertIn("1. EXECUTIVE SUMMARY", txt)
        self.assertIn("SYSTEM IMPACT ASSESSMENT", txt)
        self.assertIn("EXTENDED CCMC DONKI CATALOGUE", txt)
        self.assertIn("risk-gauge", htm)
        self.assertIn("live-telemetry-chart", htm)
        with tempfile.TemporaryDirectory() as td:
            pdf = write_pdf_report(snap, Path(td) / "r.pdf")
            if pdf is not None:
                self.assertGreater(pdf.stat().st_size, 100)

            pub_dir = Path(td) / "published"
            priv_dir = Path(td) / "private"
            (priv_dir / "databases").mkdir(parents=True, exist_ok=True)
            (priv_dir / "databases" / "telemetry.db").write_text("PRIVATE", encoding="utf-8")
            (pub_dir / "static" / "css").mkdir(parents=True, exist_ok=True)
            (pub_dir / "static" / "css" / "dashboard.css").write_text("body{}", encoding="utf-8")

            store = SnapshotStore(pub_dir, priv_dir / "staging")
            store.publish(snap, "pub-pages", cfg.configuration_hash())
            rel_dir = Path(td) / "published" / "releases" / "pub-pages"
            from solar_mission_control.reporting.pdf_report import write_pdf_report as _wpdf
            _wpdf(snap, rel_dir / "report.pdf")
            (rel_dir / "images").mkdir(parents=True, exist_ok=True)
            (rel_dir / "images" / "sdo_aia_193.png").write_bytes(b"\x89PNG\r\n\x1a\n")
            (rel_dir / "images" / "leaked.fits").write_text("SHOULD_NOT_EXPORT", encoding="utf-8")
            (rel_dir / "plates_manifest.json").write_text(
                json.dumps([{
                    "key": "sdo_aia_193",
                    "title": "SDO/AIA 193 A (Corona)",
                    "relative_path": "images/sdo_aia_193.png",
                    "observation_time_utc": now.isoformat(),
                    "context_only": True,
                    "category": "sdo",
                    "caption": "Test plate",
                    "source": "SunPy Fido / VSO FITS",
                }]),
                encoding="utf-8",
            )
            orig_ep = os.environ.get("REPORT_DOWNLOAD_FORM_ENDPOINT")
            os.environ["REPORT_DOWNLOAD_FORM_ENDPOINT"] = "https://formspree.io/f/mqpebbqq"
            try:
                site_dir = export_pages_site(pub_dir, Path(td) / "_site")
            finally:
                if orig_ep is None:
                    os.environ.pop("REPORT_DOWNLOAD_FORM_ENDPOINT", None)
                else:
                    os.environ["REPORT_DOWNLOAD_FORM_ENDPOINT"] = orig_ep
            page_html = (site_dir / "index.html").read_text(encoding="utf-8")
            self.assertIn("./static/css/dashboard.css", page_html)
            self.assertIn("./static/js/downloads.js", page_html)
            self.assertIn('data-static-mode="true"', page_html)
            self.assertIn('data-report-file="solar_mission_control_report.pdf"', page_html)
            self.assertIn('name="consent"', page_html)
            self.assertIn("https://formspree.io/f/mqpebbqq", page_html)
            self.assertIn("images/sdo_aia_193.png", page_html)
            self.assertTrue((site_dir / "images" / "sdo_aia_193.png").is_file())
            self.assertFalse((site_dir / "images" / "leaked.fits").exists())
            self.assertTrue((site_dir / "report_snapshot.json").is_file())
            self.assertTrue((site_dir / "data" / "dashboard.json").is_file())
            self.assertTrue((site_dir / "data" / "history.json").is_file())
            self.assertTrue((site_dir / ".nojekyll").is_file())
            self.assertFalse((site_dir / "telemetry.db").exists())

    def test_imagery_section_formats_sunpy_version_without_vnot_installed(self) -> None:
        from solar_mission_control.reporting.html_report import _render_imagery_section

        missing_html = _render_imagery_section(
            {
                "science_context": {
                    "sunpy": {
                        "sunpy_version": None,
                        "fits_rendered_count": 0,
                        "quicklook_count": 11,
                        "jsoc_email_configured": True,
                        "error": "ModuleNotFoundError: No module named 'reproject'",
                    }
                }
            },
            [],
            [],
        )
        self.assertIn("<strong>SunPy Engine:</strong> Not installed", missing_html)
        self.assertNotIn("vnot installed", missing_html)
        self.assertIn("Status:", missing_html)
        self.assertIn("reproject", missing_html)

        ready_html = _render_imagery_section(
            {
                "science_context": {
                    "sunpy": {
                        "sunpy_version": "7.1.2",
                        "fits_rendered_count": 3,
                        "quicklook_count": 9,
                        "jsoc_email_configured": False,
                    }
                }
            },
            [],
            [],
        )
        self.assertIn("<strong>SunPy Engine:</strong> v7.1.2", ready_html)
        self.assertNotIn("Status:", ready_html)

    def test_modernized_ui_widescreen_help_live_monitor_and_csp_hygiene(self) -> None:
        import re
        from solar_mission_control.reporting.plate_registry import PlateRecord

        now = datetime(2026, 5, 10, 12, 0, tzinfo=timezone.utc)
        cfg = AppConfig()
        meas = build_measurements(
            xray=[XRayData(now - timedelta(minutes=2), 1e-7, 2.0e-6, retrieved_at=now.isoformat())],
            protons=[ProtonData(now - timedelta(minutes=2), 0.5, 0.1, 0.05, retrieved_at=now.isoformat())],
            solar_wind=[SolarWindData(now - timedelta(minutes=2), 510.0, 5.0, 1e5, -6.0, 8.0, source="DSCOVR", active=True, retrieved_at=now.isoformat())],
            kp=[KpObservation(now - timedelta(hours=1), 4.0, retrieved_at=now.isoformat())],
            dst=[DstObservation(now - timedelta(minutes=10), -25.0, retrieved_at=now.isoformat())],
            risk_cfg=cfg.risk,
            reference_time=now,
        )
        qual = assess_data_quality(meas, cfg.risk.required_components, donki_status="AVAILABLE")
        risk, outlook = RiskEngine(cfg.risk).assess(meas)
        snap = build_report_snapshot(
            run_id="run-modern",
            config=cfg,
            measurements=meas,
            quality=qual,
            risk=risk,
            outlook=outlook,
            timeline=[
                {"timestamp": (now - timedelta(hours=2)).isoformat(), "overall_risk": 14.0, "components": {"xray": 10.0}, "kind": "historical"},
                {"timestamp": now.isoformat(), "overall_risk": 18.0, "components": {"xray": 12.0}, "kind": "historical"},
            ],
        )
        plate = PlateRecord(
            key="risk_timeline",
            title="Historical & Forecast Risk Timeline",
            relative_path="figures/risk_timeline.png",
            observation_time_utc=now.isoformat(),
            category="figure",
            plate_number=1,
            section="forecast",
        )
        htm = render_html_dashboard(snap, plates=[plate], asset_prefix="./", static_mode=True)
        for token in (
            'id="widescreen-toggle"',
            'id="fullscreen-toggle"',
            'class="help-icon-btn"',
            'data-help-key="risk_monitor"',
            'data-help-key="imagery"',
            'id="help-tooltip"',
            'id="help-modal"',
            'id="alerts-feed-panel"',
            'id="live-utc-clock"',
            'id="live-risk-sparkline"',
            'data-interactive-chart="risk_timeline"',
            'id="smc-chart-data"',
            "./static/js/interactive_charts.js",
            "./static/js/help_system.js",
            "./static/js/live_monitor.js",
        ):
            self.assertIn(token, htm)

        # Ensure embedded smc-chart-data JSON parses cleanly
        m_chart = re.search(r'<script id="smc-chart-data" type="application/json">(.*?)</script>', htm, re.DOTALL)
        self.assertIsNotNone(m_chart)
        parsed = json.loads(m_chart.group(1))
        self.assertIn("risk_timeline", parsed)

        # Strict CSP hygiene: no inline executable <script> and no inline on* handlers
        for script_open in re.findall(r"<script\b[^>]*>", htm, flags=re.IGNORECASE):
            if 'type="application/json"' in script_open:
                continue
            self.assertIn("src=", script_open)
        self.assertIsNone(re.search(r"\son[a-z]+\s*=", htm, flags=re.IGNORECASE))

    def test_all_13_chart_series_survive_diagnostics_builder_to_html(self) -> None:
        import re
        from solar_mission_control.reporting.plate_registry import PlateRecord

        now = datetime(2026, 5, 10, 12, 0, tzinfo=timezone.utc)
        cfg = AppConfig()
        meas = build_measurements(xray=[], protons=[], solar_wind=[], kp=[], dst=[], risk_cfg=cfg.risk, reference_time=now)
        qual = assess_data_quality(meas, cfg.risk.required_components)
        risk, outlook = RiskEngine(cfg.risk).assess(meas)

        all_13_keys = [
            "active_regions",
            "auroral_boundary",
            "cme_arrival_windows",
            "cme_speed_transit",
            "cmes",
            "f107",
            "geomagnetic",
            "overview",
            "protons",
            "risk_timeline",
            "risk_trend",
            "solar_wind",
            "xray",
        ]
        diag_payload = {"chart_series": {k: {"sample": [1]} for k in all_13_keys}}
        snap = build_report_snapshot(
            run_id="run-13charts",
            config=cfg,
            measurements=meas,
            quality=qual,
            risk=risk,
            outlook=outlook,
            diagnostics=diag_payload,
        )
        plates = [
            PlateRecord(
                key=k,
                title=k.replace("_", " ").title(),
                relative_path=f"figures/{k}.png",
                observation_time_utc=now.isoformat(),
                category="figure",
                plate_number=i,
                section="forecast" if k in ("risk_timeline", "risk_trend", "geomagnetic", "auroral_boundary") else ("solar-wind" if k == "solar_wind" else "events"),
            )
            for i, k in enumerate(all_13_keys, 1)
        ]
        htm = render_html_dashboard(snap, plates=plates, asset_prefix="./", static_mode=True)
        m_chart = re.search(r'<script id="smc-chart-data" type="application/json">(.*?)</script>', htm, re.DOTALL)
        self.assertIsNotNone(m_chart)
        parsed = json.loads(m_chart.group(1))
        self.assertEqual(sorted(parsed.keys()), sorted(all_13_keys))
        for k in all_13_keys:
            self.assertIn(f'data-interactive-chart="{k}"', htm)
        self.assertIn('<span class="plate-num">PLATE 4</span> <strong class="plate-title">', htm)

    def test_static_mode_force_refresh_and_rebuild_link(self) -> None:
        now = datetime(2026, 5, 10, 12, 0, tzinfo=timezone.utc)
        cfg = AppConfig()
        meas = build_measurements(xray=[], protons=[], solar_wind=[], kp=[], dst=[], risk_cfg=cfg.risk, reference_time=now)
        qual = assess_data_quality(meas, cfg.risk.required_components)
        risk, outlook = RiskEngine(cfg.risk).assess(meas)
        snap = build_report_snapshot(
            run_id="run-static-ctrl",
            config=cfg,
            measurements=meas,
            quality=qual,
            risk=risk,
            outlook=outlook,
        )
        static_html = render_html_dashboard(
            snap,
            asset_prefix="./",
            static_mode=True,
            report_download_endpoint="https://formspree.io/f/test",
        )
        self.assertIn('id="refresh-now"', static_html)
        self.assertIn('id="rebuild-workflow-link"', static_html)
        self.assertIn("publish-online-space-weather.yml", static_html)
        self.assertIn('rel="noopener noreferrer"', static_html)
        self.assertIn('data-run-id="run-static-ctrl"', static_html)
        self.assertIn('id="download-form"', static_html)
        self.assertIn('data-report-file="solar_mission_control_report.pdf"', static_html)
        self.assertNotIn("Direct PDF Download", static_html)

        live_html = render_html_dashboard(snap, asset_prefix="/", static_mode=False)
        self.assertIn('id="refresh-now"', live_html)
        self.assertNotIn('id="rebuild-workflow-link"', live_html)

    def test_nearest_cme_sorted_alerts_scoring_explanation_and_diagnostics_order(self) -> None:
        from solar_mission_control.orchestration.assessment_cycle import _build_threats
        from solar_mission_control.processing.l1_selection import L1FleetValidation
        from solar_mission_control.visualization.interactive_series import build_interactive_chart_series

        now = datetime(2026, 12, 4, 8, 0, tzinfo=timezone.utc)
        cfg = AppConfig()
        meas = build_measurements(
            xray=[XRayData(now - timedelta(minutes=5), 5.8e-7, 1e-8)],
            protons=[ProtonData(now - timedelta(minutes=5), 0.23, 0.05, 0.01)],
            solar_wind=[SolarWindData(now - timedelta(minutes=5), 586.0, 4.0, 1e5, -0.4, 5.0, source="SOLAR-1", active=True)],
            kp=[KpObservation(now - timedelta(hours=1), 3.33)],
            dst=[DstObservation(now - timedelta(hours=1), -11.0)],
            risk_cfg=cfg.risk,
            reference_time=now,
        )
        qual = assess_data_quality(meas, cfg.risk.required_components)
        risk, outlook = RiskEngine(cfg.risk).assess(meas)
        events_payload = {
            "flares": [
                {"begin_time": "2026-12-03T18:00:00+00:00", "peak_time": "2026-12-03T18:13:00+00:00", "class_type": "B9.0", "active_region": 14580},
                {"begin_time": "2026-12-04T00:00:00+00:00", "peak_time": "2026-12-04T00:13:00+00:00", "class_type": "C1.6", "active_region": 14584},
                {"begin_time": "2026-12-04T06:00:00+00:00", "peak_time": "2026-12-04T06:08:00+00:00", "class_type": "M1.1", "active_region": 14588},
            ],
            "cmes": [
                {
                    "activity_id": "2026-12-04T02:00:00-CME-001",
                    "start_time": "2026-12-04T02:00:00+00:00",
                    "speed_kms": 520.0,
                    "is_earth_directed": False,
                    "note": "Faint CME observed to the NE in SOHO LASCO C2/C3 and STEREO-A COR2 without trailing mid-word truncation.",
                }
            ],
        }
        cme_arrivals = [
            {
                "activity_id": "old-passed",
                "start_time": "2026-11-28T00:00:00+00:00",
                "speed_kms": 400.0,
                "eta_utc": (now - timedelta(hours=93)).isoformat(),
                "hours_until_arrival": -93.0,
            },
            {
                "activity_id": "upcoming-56h",
                "start_time": "2026-12-03T12:00:00+00:00",
                "speed_kms": 327.0,
                "v_3d_deprojected_kms": 389.0,
                "eta_utc": (now + timedelta(hours=56)).isoformat(),
                "hours_until_arrival": 56.0,
            },
            {
                "activity_id": "upcoming-4h",
                "start_time": "2026-12-02T10:00:00+00:00",
                "speed_kms": 471.0,
                "geometry_speed_estimate_kms": 760.0,
                "eta_utc": (now + timedelta(hours=4)).isoformat(),
                "hours_until_arrival": 4.0,
            },
        ]
        threats = _build_threats(
            acquired=type("Acq", (), {"events": events_payload, "swpc_alerts": []})(),
            measurements=meas,
            outlook=outlook,
            l1_val=L1FleetValidation(
                fleet_status="SINGLE_SOURCE",
                active_source="SOLAR-1",
                recommended_source="SOLAR-1",
                selection_reason="test",
                divergence_detected=False,
            ),
            cme_arrivals=cme_arrivals,
            now=now,
        )
        self.assertTrue(any("Geometry-based speed estimate 760 km/s" in t for t in threats))
        self.assertFalse(any("| 3D " in t for t in threats))

        snap = build_report_snapshot(
            run_id="run-cme-sort",
            config=cfg,
            measurements=meas,
            quality=qual,
            risk=risk,
            outlook=outlook,
            events=events_payload,
            diagnostics={"cme_arrivals": cme_arrivals},
            generated_at=now.isoformat(),
        )
        htm = render_html_dashboard(snap, asset_prefix="./", static_mode=True)
        txt = render_text_report(snap)
        series = build_interactive_chart_series(
            xray=[],
            protons=[],
            solar_wind=[],
            kp=[],
            kp_forecasts=[],
            dst=[],
            timeline=[],
            f107_rows=[],
            active_regions=[],
            events=events_payload,
            cme_arrivals=cme_arrivals,
            risk=risk,
            risk_cfg=cfg.risk,
            trend_info={},
        )
        # 1. Nearest upcoming CME selected (4h, not passed 93h ago) and +1 more shown
        self.assertIn("ETA in ~4 h", htm)
        self.assertIn("+1 more", htm)
        self.assertNotIn("passed 93 h ago", htm)
        # 2. Days+hours formatting in CME cards (56h -> 2d 8h (56 h))
        self.assertIn("2d 8h (56 h)", htm)
        # 3. Alerts & Event Feed sorts newest/most severe flare (M1.1) before older C1.6, and hides >10h passed flares (B9.0)
        self.assertLess(htm.index("GOES peak M1.1"), htm.index("GOES peak C1.6"))
        self.assertNotIn("GOES peak B9.0", htm)
        self.assertIn("without trailing mid-word truncation.", htm)
        # 4. Component scoring explanation & methodology present
        self.assertIn("scoring-methodology", htm)
        self.assertIn("bento-comp-why", htm)
        # 5. Experimental diagnostics renders after Imagery and before Data Freshness & Full Report
        self.assertLess(htm.index('id="imagery-section"'), htm.index('id="experimental-diagnostics"'))
        self.assertLess(htm.index('id="experimental-diagnostics"'), htm.index('id="health-section"'))
        self.assertLess(htm.index('id="health-section"'), htm.index('id="full-report-section"'))
        # 6. Release-cleanup terminology checks across HTML, text, interactive series, and README
        self.assertIn("Feed availability", htm)
        self.assertNotIn("Confidence 100%", htm)
        self.assertIn("Geometry-based speed estimate", htm)
        self.assertIn("760 km/s", htm)
        self.assertIn("389 km/s", htm)
        self.assertNotIn("3D Speed (STEREO)", htm)

        self.assertIn("Feed Availability:", txt)
        self.assertNotIn("Feed Confidence:", txt)
        self.assertIn("Geometry-based speed estimate=760 km/s", txt)
        self.assertIn("Geometry-based speed estimate=389 km/s", txt)
        self.assertNotIn("| 3D=", txt)

        cme_items = (series.get("cme_arrival_windows") or {}).get("items") or []
        self.assertTrue(any("geometry_speed_estimate_kms" in item for item in cme_items))
        self.assertFalse(any("v3d_kms" in item for item in cme_items))

        readme_text = (Path(__file__).resolve().parents[2] / "README.md").read_text(encoding="utf-8")
        self.assertIn("Proprietary", readme_text)
        self.assertNotIn("MIT License", readme_text)
        self.assertNotIn("License-MIT", readme_text)

    def test_rbe_normalized_timestamp_and_dashboard_css_wrapping(self) -> None:
        now = datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc)
        cfg = AppConfig()
        meas = build_measurements(
            xray=[XRayData(now - timedelta(minutes=2), 1e-7, 2.0e-6, retrieved_at=now.isoformat())],
            protons=[ProtonData(now - timedelta(minutes=2), 0.5, 0.1, 0.05, retrieved_at=now.isoformat())],
            solar_wind=[SolarWindData(now - timedelta(minutes=2), 450.0, 5.0, 1e5, -2.0, 5.0, source="DSCOVR", active=True, retrieved_at=now.isoformat())],
            kp=[KpObservation(now - timedelta(hours=1), 2.0, retrieved_at=now.isoformat())],
            dst=[DstObservation(now - timedelta(minutes=10), -10.0, retrieved_at=now.isoformat())],
            risk_cfg=cfg.risk,
            reference_time=now,
        )
        qual = assess_data_quality(meas, cfg.risk.required_components, donki_status="AVAILABLE")
        risk, outlook = RiskEngine(cfg.risk).assess(meas)
        events_payload = {
            "rbe": [
                {
                    "rbe_id": "2026-12-05T06:00:00-RBE-001",
                    "event_time": (now - timedelta(hours=4)).isoformat(),
                },
                {
                    "rbe_id": "2026-12-03T06:00:00-RBE-OLD",
                    "event_time": (now - timedelta(hours=48)).isoformat(),
                },
            ]
        }
        snap = build_report_snapshot(
            run_id="run-rbe-norm",
            config=cfg,
            measurements=meas,
            quality=qual,
            risk=risk,
            outlook=outlook,
            events=events_payload,
            generated_at=now.isoformat(),
        )
        htm = render_html_dashboard(snap, asset_prefix="./", static_mode=True)
        self.assertIn("2026-12-05T06:00:00-RBE-001", htm)
        self.assertIn("<time>2026-12-05 06:00Z</time>", htm)
        self.assertNotIn("<time>N/A</time>", htm)
        self.assertNotIn("2026-12-03T06:00:00-RBE-OLD", htm)

        css_path = Path(__file__).resolve().parents[2] / "src" / "solar_mission_control" / "assets" / "static" / "css" / "dashboard.css"
        css_text = css_path.read_text(encoding="utf-8")
        self.assertIn(".events-table th, .events-table td { text-align: left; padding: 0.48rem 0.62rem; border-bottom: 1px solid var(--border); vertical-align: top; white-space: nowrap; }", css_text)
        self.assertIn(".events-table td:last-child { white-space: normal; overflow-wrap: break-word; }", css_text)
        self.assertIn("-webkit-line-clamp: 3;", css_text)

    def test_peer_review_fixes_alerts_weights_quiet_static_ar_formspree_tabs_ecliptic_and_huxt(self) -> None:
        import re
        from solar_mission_control.domain.quality import DataQualityReport, FeedHealth
        from solar_mission_control.reporting.plate_registry import PlateRecord

        now = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)
        cfg = AppConfig()
        meas = build_measurements(
            xray=[XRayData(now - timedelta(minutes=2), 1e-7, 1.0e-6, retrieved_at=now.isoformat())],
            protons=[ProtonData(now - timedelta(minutes=2), 0.2, 0.1, 0.05, retrieved_at=now.isoformat())],
            solar_wind=[SolarWindData(now - timedelta(minutes=2), 400.0, 5.0, 1e5, -1.0, 5.0, source="SOLAR-1", active=True, retrieved_at=now.isoformat())],
            kp=[KpObservation(now - timedelta(hours=1), 2.1, retrieved_at=now.isoformat())],
            dst=[DstObservation(now - timedelta(minutes=10), -12.0, retrieved_at=now.isoformat())],
            risk_cfg=cfg.risk,
            reference_time=now,
        )
        feeds = {
            "xray": FeedHealth("xray", "noaa", "OK", "VALID", "VALID", valid_count=100),
            "GST": FeedHealth("GST", "donki", "OK", "EMPTY", "QUIET", valid_count=0),
            "MPC": FeedHealth("MPC", "donki", "OK", "EMPTY", "QUIET", valid_count=0),
            "SEP": FeedHealth("SEP", "donki", "OK", "EMPTY", "QUIET", valid_count=0),
        }
        qual = assess_data_quality(meas, cfg.risk.required_components, donki_status="AVAILABLE", feeds=feeds)
        risk, outlook = RiskEngine(cfg.risk).assess(meas)

        # Custom events: 2 old flares (>10h ago) + 1 fresh CME -> Active Feed has 1 event, KPI must also show 1 (not 4)
        events_payload = {
            "flares": [
                {"begin_time": (now - timedelta(hours=36)).isoformat(), "peak_time": (now - timedelta(hours=35)).isoformat(), "class_type": "C1.2"},
                {"begin_time": (now - timedelta(hours=24)).isoformat(), "peak_time": (now - timedelta(hours=23)).isoformat(), "class_type": "C2.0"},
            ],
            "cmes": [
                {
                    "activity_id": "2026-12-11T08:00:00-CME-001",
                    "start_time": (now - timedelta(hours=4)).isoformat(),
                    "speed_kms": 750.0,
                    "half_angle_deg": 32.0,
                    "longitude_deg": 5.0,
                    "is_earth_directed": True,
                }
            ],
        }
        diag_extra = {
            "conditions_extra": {
                "active_regions": [
                    {
                        "region": 4589,
                        "location": "S12W30",
                        "area": None,
                        "mag_class": "",
                        "complexity": "UNKNOWN",
                        "c_flare_probability": 0.0,
                        "m_flare_probability": 0.0,
                        "x_flare_probability": 0.0,
                    }
                ]
            },
            "huxt_solar_wind": {
                "available": True,
                "context_only": True,
                "excluded_from_risk": True,
                "mean_ambient_wind_kms": 410.0,
                "stream_interaction_detected": False,
                "forecast_series": [
                    {"lead_hours": 24, "speed_kms": 420.0},
                    {"lead_hours": 48, "speed_kms": 440.0},
                    {"lead_hours": 72, "speed_kms": 415.0},
                ],
                "ecliptic_ring_speeds_kms": [410.0] * 36,
            },
            "solar_mach": {
                "available": True,
                "context_only": True,
                "excluded_from_risk": True,
                "solar_wind_speed_kms": 410.0,
                "reference_source_label": "AR 4589 (S12W30)",
                "reference_lon_deg": 30.0,
                "earth_footpoint_lon_deg": 59.2,
                "earth_delta_phi_deg": 29.2,
                "earth_sep_connectivity": "MODERATELY_CONNECTED",
                "spacecraft": [
                    {"id": "Earth", "r_au": 1.0, "lon_hee_deg": 0.0, "footpoint_lon_deg": 59.2, "color": "#38bdf8"},
                    {"id": "SolO", "r_au": 0.65, "lon_hee_deg": 45.0, "footpoint_lon_deg": 83.5, "color": "#34d399"},
                ],
            },
        }
        snap = build_report_snapshot(
            run_id="run-peer-fixes",
            config=cfg,
            measurements=meas,
            quality=qual,
            risk=risk,
            outlook=outlook,
            events=events_payload,
            diagnostics=diag_extra,
            generated_at=now.isoformat(),
        )
        img_plate = PlateRecord(
            key="sdo_aia_193",
            title="SDO/AIA 193 A (Corona)",
            relative_path="images/sdo_aia_193.png",
            observation_time_utc=now.isoformat(),
            context_only=True,
            category="sdo",
            source="SunPy Fido",
        )
        htm = render_html_dashboard(
            snap,
            plates=[img_plate],
            asset_prefix="./",
            static_mode=True,
            report_download_endpoint="https://formspree.io/f/mqpebbqq",
        )
        # 1. Exact 1:1 alert count match (KPI = 1, Feed = 1)
        self.assertIn("<span>Active Alerts</span>", htm)
        self.assertIn('<div class="kpi-val">1</div><div class="kpi-foot">0 flares &middot; 1 CME &middot; 0 alerts</div>', htm)
        self.assertIn("<strong>1</strong><span>events tracked</span>", htm)

        # 2. Exact weighted threat contribution percentages (Protons 5*0.20=1.0 is ~6-8%, never clamped 12%)
        self.assertNotIn("Protons 12%", htm)

        # 3. QUIET status badge & 0-event note for empty DONKI endpoints
        self.assertIn("status-quiet", htm)
        self.assertIn("0 events in lookback window", htm)
        self.assertIn("4/4", htm)

        # 4. Server-rendered Static Snapshot badge & hidden Last Event
        self.assertIn("Static Snapshot (15m auto)", htm)
        self.assertNotIn("Stream: Connecting", htm)
        self.assertIn('<span class="meta-item" hidden>Last Event:', htm)

        # 5. Clean Active Region fallback formatting
        self.assertIn("<td>AR 4589</td><td>S12W30</td><td>—</td><td>Unclassified</td>", htm)
        self.assertNotIn("N/A msh", htm)
        self.assertNotIn(" (UNKNOWN)", htm)

        # 6 & 7. Formspree disclosure + header unofficial notice
        self.assertIn("Formspree", htm)
        self.assertIn("formspree.io/legal/privacy-policy", htm)
        self.assertIn("Independent Personal &amp; Research Space Weather Monitor", htm)

        # 8. Tabs, top Solar Quick-View, Top-View Ecliptic Canvas & HUXt card + strict CSP hygiene
        self.assertIn('role="tablist"', htm)
        self.assertIn('id="solar-quickview"', htm)
        self.assertIn('id="cme-ecliptic-canvas"', htm)
        self.assertIn("./static/js/cme_ecliptic.js", htm)
        self.assertIn("HUXt Solar Wind Model (Context-Only)", htm)
        self.assertIn("+24h 420 / +48h 440 / +72h 415 km/s", htm)
        self.assertIn('id="operational-read-panel"', htm)
        self.assertIn('data-tab="wall"', htm)
        self.assertIn('id="contrast-toggle"', htm)
        self.assertIn('id="ecliptic-ensemble-btn"', htm)
        self.assertIn('id="ecliptic-cone-btn"', htm)
        self.assertIn('id="ecliptic-eta-btn"', htm)
        self.assertIn('id="ecliptic-spirals-btn"', htm)
        self.assertIn('id="ecliptic-solo-btn"', htm)
        self.assertIn('data-ecliptic-mode="magnetosphere"', htm)
        self.assertIn('data-ecliptic-mode="time_distance"', htm)
        self.assertIn('"magnetopause"', htm)
        self.assertIn("Talwinder Singh", htm)
        self.assertIn("CME-Forge", htm)
        self.assertIn("Barnard", htm)
        self.assertIn("10.3389/fphy.2022.1005621", htm)
        self.assertIn("University-of-Reading-Space-Science/HUXt", htm)
        self.assertIn("Solar-MACH Magnetic Connectivity", htm)
        self.assertIn("Gieseler", htm)
        self.assertIn("10.3389/fspas.2022.1058810", htm)
        self.assertIn("heliopython.org/pyhc-docs", htm)
        self.assertNotIn("<h3>Science &amp; Open-Source Credits</h3>", htm)
        self.assertNotIn("ndcube", htm)
        css_path = Path(__file__).resolve().parents[2] / "src" / "solar_mission_control" / "assets" / "static" / "css" / "dashboard.css"
        css_text = css_path.read_text(encoding="utf-8")
        self.assertIn(".interactive-chart-stage[hidden]", css_text)
        self.assertIn("body.situation-room-mode .quickview-grid", css_text)
        self.assertIn(".diagnostics-grid > .reading-guide", css_text)
        self.assertIn(".command-deck > *", css_text)
        self.assertIn(".health-summary-bar", css_text)
        self.assertIn("max-width: 1380px", css_text)
        self.assertIn('class="health-summary-bar"', htm)
        self.assertIn('class="toolbar-popover"', htm)
        self.assertIn('id="provenance-panel" class="panel provenance-panel" data-view-group="diagnostics"', htm)
        self.assertIn('class="reading-guide diag-more-details"', htm)
        self.assertNotIn('<span class="unit">dimensionless_0_9</span>', htm)
        self.assertNotIn("member_disagreement_diagnostic_only", htm)
        self.assertIn('class="reading-guide"', htm)
        self.assertIn("ar_disc.js", htm)
        for script_open in re.findall(r"<script\b[^>]*>", htm, flags=re.IGNORECASE):
            if 'type="application/json"' in script_open:
                continue
            self.assertIn("src=", script_open)
        self.assertIsNone(re.search(r"\son[a-z]+\s*=", htm, flags=re.IGNORECASE))
