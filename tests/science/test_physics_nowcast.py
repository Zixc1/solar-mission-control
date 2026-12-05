"""Science tests for L1-to-Earth propagation, driving family, stale suppression, and asset watches."""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

from tests import conftest  # noqa: F401
from solar_mission_control.config.models import AppConfig
from solar_mission_control.domain.telemetry import SolarWindData
from solar_mission_control.processing.quality_assessment import assess_data_quality, build_measurements
from solar_mission_control.publication.snapshot_builder import build_report_snapshot
from solar_mission_control.reporting.html_report import render_html_dashboard
from solar_mission_control.risk.engine import RiskEngine
from solar_mission_control.science.auroral_screening import estimate_auroral_boundary
from solar_mission_control.science.coupling import compute_magnetosphere_coupling, dynamic_pressure_npa
from solar_mission_control.science.magnetopause import shue_magnetopause_standoff
from solar_mission_control.science.physics_nowcast import build_physics_nowcast_advisory, propagate_l1_to_earth
from solar_mission_control.science.shock_analysis import detect_interplanetary_shock


class TestPhysicsNowcast(unittest.TestCase):
    def test_ballistic_l1_propagation_and_stale_suppression(self) -> None:
        now = datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc)
        fresh = propagate_l1_to_earth(now - timedelta(minutes=5), 500.0, reference_time=now)
        self.assertEqual(fresh["data_freshness"], "fresh")
        self.assertEqual(fresh["propagation_quality"], "nominal")
        self.assertFalse(fresh["source_already_propagated"])
        self.assertEqual(fresh["lead_time_minutes"], 50.0)
        self.assertIsNotNone(fresh["estimated_arrival_utc"])
        self.assertEqual(
            fresh["arrival_interval_utc"]["early_utc"],
            (now - timedelta(minutes=5) + timedelta(minutes=40)).isoformat(),
        )
        self.assertEqual(
            fresh["arrival_interval_utc"]["late_utc"],
            (now - timedelta(minutes=5) + timedelta(minutes=60)).isoformat(),
        )

        stale = propagate_l1_to_earth(now - timedelta(minutes=45), 500.0, reference_time=now)
        self.assertEqual(stale["data_freshness"], "stale")
        self.assertEqual(stale["propagation_quality"], "unavailable")
        self.assertIsNone(stale["estimated_arrival_utc"])
        self.assertIsNone(stale["arrival_interval_utc"])

    def test_driving_family_magnetopause_watch_and_asset_separation(self) -> None:
        now = datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc)
        sw = []
        for i in range(60):
            ts = now - timedelta(minutes=59 - i)
            # Ramp speed & southward Bz in last 15 min to trigger increasing trend + GEO compression
            if i >= 45:
                speed, dens, bz, bt = 700.0, 22.0, -18.0, 19.0
            else:
                speed, dens, bz, bt = 400.0, 5.0, -2.0, 4.0
            sw.append(SolarWindData(ts, speed, dens, 1.5e5, bz, 3.0, bt, source="DSCOVR", active=True))

        pdyn = dynamic_pressure_npa(700.0, 22.0)
        mp = shue_magnetopause_standoff(pdyn, -18.0).to_dict()
        coup = compute_magnetosphere_coupling(sw, kp=5.0)
        shk = detect_interplanetary_shock(sw).to_dict()
        aur = estimate_auroral_boundary(5.0).to_dict()
        self.assertEqual(aur["coordinate_frame"], "geomagnetic_dipole_approx")
        self.assertEqual(aur["uncertainty_deg"], 2.5)
        self.assertIn("candidate", shk["summary"].lower())

        adv = build_physics_nowcast_advisory(
            sw,
            coupling=coup,
            magnetopause=mp,
            shock=shk,
            auroral=aur,
            xray_flux_long=2.0e-7,  # quiet X-ray
            proton_10mev=0.3,       # quiet protons
            kp=5.0,
            reference_time=now,
        )
        self.assertTrue(adv["shadow_only"])
        self.assertTrue(adv["excluded_from_operational_composite"])
        self.assertEqual(adv["driving_family"]["trend"], "increasing")
        self.assertTrue(adv["magnetopause_watch"]["subsolar_geo_screen_triggered"])
        self.assertLessEqual(adv["magnetopause_watch"]["min_r0_6h_re"], 6.6)
        self.assertEqual(adv["asset_watches"]["geo_satellites"]["status"], "WATCH")
        self.assertEqual(adv["asset_watches"]["power_grids_pipelines"]["status"], "WATCH")
        # HF/Aviation/Radiation must NOT trigger solely from solar-wind coupling when X-ray/protons are quiet
        self.assertEqual(adv["asset_watches"]["hf_aviation_radiation"]["status"], "NOMINAL")

        cfg = AppConfig()
        meas = build_measurements(xray=[], protons=[], solar_wind=sw, kp=[], dst=[], risk_cfg=cfg.risk, reference_time=now)
        qual = assess_data_quality(meas, cfg.risk.required_components)
        risk, outlook = RiskEngine(cfg.risk).assess(meas)
        snap = build_report_snapshot(
            run_id="run-phys-nc",
            config=cfg,
            measurements=meas,
            quality=qual,
            risk=risk,
            outlook=outlook,
            diagnostics={"physics_nowcast": adv, "magnetopause": mp, "auroral": aur, "coupling": coup, "shock": shk},
            generated_at=now.isoformat(),
        )
        htm = render_html_dashboard(snap, asset_prefix="./", static_mode=True)
        self.assertIn("L1→Earth Physics Nowcast (Shadow)", htm)
        self.assertIn("Subsolar GEO screen", htm)
        self.assertIn("±2.5° geomag", htm)
