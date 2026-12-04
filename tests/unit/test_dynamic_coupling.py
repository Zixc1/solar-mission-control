"""Unit tests for prolonged southward IMF, cumulative coupling, and dynamic_coupling_ridge shadow candidate."""

from __future__ import annotations

import unittest
from datetime import datetime, timedelta, timezone

from tests import conftest  # noqa: F401
from solar_mission_control.config.models import AppConfig
from solar_mission_control.domain.telemetry import DstObservation, KpObservation, SolarWindData
from solar_mission_control.nowcasting.features import build_hourly_features
from solar_mission_control.nowcasting.shadow import ShadowCandidateSpec, ShadowEvaluator
from solar_mission_control.processing.l1_selection import L1SourceSelection
from solar_mission_control.science.coupling import compute_cumulative_coupling_metrics


class TestDynamicCoupling(unittest.TestCase):
    def test_cumulative_coupling_and_prolonged_southward_bz(self) -> None:
        t0 = datetime(2026, 12, 4, 0, 0, tzinfo=timezone.utc)
        sw = [
            SolarWindData(
                timestamp=t0 + timedelta(hours=i),
                speed=500.0 + 20.0 * (i % 3),
                density=8.0,
                temperature=1.2e5,
                bz=-12.0 if i >= 4 else -2.0,
                by=3.0,
                bt=12.4 if i >= 4 else 3.6,
                source="DSCOVR",
                active=True,
            )
            for i in range(8)
        ]
        metrics = compute_cumulative_coupling_metrics(sw)
        self.assertTrue(metrics["prolonged_southward_imf_flag"])
        self.assertGreaterEqual(metrics["continuous_southward_bz5_hours"], 3.0)
        self.assertGreater(metrics["southward_bz_lt_10_hours_6h"], 2.0)
        self.assertGreater(metrics["integrated_epsilon_gj_6h"], 0.0)
        self.assertGreater(metrics["integrated_newell_6h"], 0.0)
        self.assertGreater(metrics["speed_std_6h_kms"], 0.0)

    def test_hourly_features_and_dynamic_coupling_ridge_shadow(self) -> None:
        t0 = datetime(2026, 12, 1, 0, 0, tzinfo=timezone.utc)
        sw = []
        dst = []
        kp = []
        for i in range(48):
            ts = t0 + timedelta(hours=i)
            bz = -10.0 if 30 <= i <= 38 else -2.0
            speed = 550.0 if 30 <= i <= 40 else 400.0
            sw.append(SolarWindData(ts, speed, 6.0, 1e5, bz, 2.0, abs(bz) + 1.0, source="DSCOVR", active=True))
            dst.append(DstObservation(ts, -45.0 if 32 <= i <= 42 else -12.0))
            kp.append(KpObservation(ts, 5.0 if 32 <= i <= 42 else 2.0))

        vectors = build_hourly_features(sw, dst, kp)
        self.assertEqual(len(vectors), 48)
        self.assertGreater(vectors[36].southward_bz5_hours_6h, 0.0)
        self.assertGreater(vectors[36].cum_newell_6h, 0.0)
        self.assertGreater(vectors[36].cum_ey_pos_6h, 0.0)

        cfg = AppConfig()
        evaluator = ShadowEvaluator(
            cfg,
            [
                ShadowCandidateSpec(
                    model_id="smc_dyn_coupling_ridge",
                    model_version="6.3.0-shadow",
                    family="dynamic_coupling_ridge",
                    description="Dynamic southward-IMF & cumulative coupling Ridge candidate",
                    mode="dynamic_coupling_ridge",
                )
            ],
        )
        res = evaluator.evaluate_step(
            solar_wind=sw,
            dst=dst,
            kp=kp,
            l1_selection=L1SourceSelection(
                selected_source="DSCOVR",
                selection_reason="primary",
                policy="fleet_recommended",
            ),
            reference_time=t0 + timedelta(hours=47),
        )
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0]["fallback_mode"], "dynamic_coupling_ridge")
        issuance = res[0]["issuance"]
        self.assertTrue(issuance.available)
        self.assertIn("1h", issuance.predictions)
        self.assertIn("southward_bz5_hours_6h", issuance.inputs)
