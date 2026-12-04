import hashlib
import json
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from tests import conftest  # noqa: F401
from solar_mission_control.config.models import AppConfig
from solar_mission_control.domain.enums import ModelLifecycleStage
from solar_mission_control.domain.telemetry import DstObservation, KpObservation, SolarWindData
from solar_mission_control.nowcasting.model_registry import ModelRecord, ModelRegistry
from solar_mission_control.nowcasting.service import NowcastingService
from solar_mission_control.nowcasting.shadow import ShadowCandidateSpec, ShadowEvaluator
from solar_mission_control.processing.l1_selection import L1SourceSelection
from solar_mission_control.verification.forecast_value import build_gate_evidence, evaluate_forecast_value
from solar_mission_control.verification.promotion_gate import (
    PromotionCriteria,
    apply_release_gate_disposition,
    evaluate_promotion_gate,
)


class TestForecastValueV62(unittest.TestCase):
    def test_frozen_dataset_manifest_checksum_and_split_integrity(self):
        ds_dir = Path(__file__).resolve().parents[2] / "datasets" / "v6_2_eval"
        manifest = json.loads((ds_dir / "manifest.json").read_text(encoding="utf-8"))
        ds_bytes = (ds_dir / manifest["dataset_file"]).read_bytes()
        self.assertEqual(hashlib.sha256(ds_bytes).hexdigest(), manifest["sha256"])

        payload = json.loads(ds_bytes.decode("utf-8"))
        records = payload["records"]
        self.assertEqual(len(records), 720)
        self.assertGreaterEqual(manifest["splits"]["purge_gap"]["hours"], 6)

        qualities = {r["input_quality"] for r in records}
        self.assertEqual(qualities, {"VALID", "DESPIKED", "DEGRADED_GAP"})
        self.assertTrue(any(r["availability_status"] == "UNKNOWN_LEGACY" and r["first_seen_at"] is None for r in records))
        self.assertTrue(any(r["source_switched"] for r in records if r["split"] == "untouched_eval"))

    def test_prospective_shadow_evaluation_non_intrusive(self):
        cfg = AppConfig()
        t0 = datetime(2026, 5, 10, 0, 0, tzinfo=timezone.utc)
        sw = [
            SolarWindData(t0 + timedelta(hours=i), 480.0, 6.0, 1e5, -6.0, 2.0, 7.0, source="DSCOVR", active=True)
            for i in range(48)
        ]
        dst = [DstObservation(t0 + timedelta(hours=i), -20.0 - 0.5 * i) for i in range(48)]
        kp = [KpObservation(t0 + timedelta(hours=i), 3.0) for i in range(48)]
        sel = L1SourceSelection("DSCOVR", "test", "fleet_recommended")

        svc = NowcastingService(cfg)
        shadow = ShadowEvaluator(
            cfg,
            [
                ShadowCandidateSpec("smc_cand_phys_ridge", "6.2.0", "blend", "test", "phys_ridge", ModelLifecycleStage.SHADOW),
                ShadowCandidateSpec("smc_cand_degraded", "6.2.0", "phys", "test", "physical_only", ModelLifecycleStage.SHADOW),
            ],
        )
        ref = t0 + timedelta(hours=47)
        op_only = svc.issue(solar_wind=sw, dst=dst, kp=kp, l1_selection=sel, reference_time=ref, archive=False)
        op_with_sh, sh_list = svc.issue_with_shadow(
            solar_wind=sw,
            dst=dst,
            kp=kp,
            l1_selection=sel,
            shadow_evaluator=shadow,
            conformal_by_model={"smc_cand_phys_ridge": {1: 12.0, 3: 20.0, 6: 30.0}},
            input_quality="VALID",
            reference_time=ref,
            archive=False,
        )
        self.assertEqual(op_only.forecast_id, op_with_sh.forecast_id)
        self.assertEqual(op_only.input_snapshot_id, op_with_sh.input_snapshot_id)
        self.assertEqual(len(sh_list), 2)
        self.assertEqual(sh_list[0]["issuance"].input_snapshot_id, op_only.input_snapshot_id)
        self.assertIsNotNone(sh_list[0]["issuance"].predictions["3h"].conformal_lower_nt)

    def test_five_axis_breakdowns_episodes_intervals_and_experimental_retention(self):
        t0 = datetime(2026, 1, 16, 6, 0, tzinfo=timezone.utc)
        rows = []
        # Create 60 synthetic records spanning quiet + 1 storm episode + degraded/switched slices
        for i in range(60):
            ts = (t0 + timedelta(hours=i)).isoformat()
            obs = -75.0 if 20 <= i <= 30 else -15.0
            for h in (1, 3, 6):
                pred = -70.0 if 20 <= i <= 30 else -14.0
                rows.append({
                    "horizon_hours": h,
                    "target_start": ts,
                    "predicted_dst_nt": pred,
                    "observed_dst_nt": obs,
                    "persistence_dst_nt": -40.0 if 20 <= i <= 30 else -20.0,
                    "climatology_dst_nt": -18.0,
                    "lower_nt": pred - 15.0,
                    "upper_nt": pred + 15.0,
                    "ensemble_spread_nt": 4.0,
                    "input_quality": "DEGRADED_GAP" if i in (5, 6) else ("DESPIKED" if i == 10 else "VALID"),
                    "source_switched": (15 <= i <= 25),
                    "fallback_mode": "persistence_only_fallback" if i in (5, 6) else "phys_ridge_blend",
                })

        summary = evaluate_forecast_value(rows, truth_mode="as_known_then", alpha=0.10)
        for key in ("by_horizon", "by_regime", "by_input_quality", "by_source_switch", "by_fallback_mode"):
            self.assertIn(key, summary)
            self.assertGreater(len(summary[key]), 0)
        self.assertEqual(summary["storm_episodes"]["observed_episodes"], 1)
        self.assertEqual(summary["storm_episodes"]["detected_events"], 1)
        self.assertEqual(summary["storm_episodes"]["missed_events"], 0)
        self.assertIsNotNone(summary["overall"]["uncertainty"]["winkler_score"])

        # Test failing candidate is strictly retained as EXPERIMENTAL
        reg = ModelRegistry()
        reg.register(ModelRecord("smc_weak_candidate", "6.2.0", ModelLifecycleStage.CANDIDATE, "test", "weak"))
        bad_ev = build_gate_evidence(summary, availability_aware=True, untouched_eval_period=True)
        bad_ev["skill_vs_persistence"] = -0.12
        bad_ev["bootstrap_skill_ci_low"] = -0.25
        criteria = PromotionCriteria(
            min_eval_samples=30,
            min_skill_vs_persistence=0.05,
            min_storm_samples=5,
            min_storm_skill_vs_persistence=0.05,
            require_positive_bootstrap_ci_lower=True,
        )
        gate_res = evaluate_promotion_gate(bad_ev, criteria)
        self.assertFalse(gate_res.passed)
        disp = apply_release_gate_disposition(reg, "smc_weak_candidate", "6.2.0", gate_res, bad_ev)
        self.assertEqual(disp.stage, ModelLifecycleStage.EXPERIMENTAL)
        self.assertFalse(disp.verification_evidence["gate_passed"])
        self.assertGreater(len(disp.verification_evidence["gate_failures"]), 0)
