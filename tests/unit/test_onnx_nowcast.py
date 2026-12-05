"""Unit tests for hardened OnnxNowcastMember, zero-dep ONNX opset-13 export, and shadow modes."""

from __future__ import annotations

import importlib.util
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from tests import conftest  # noqa: F401
from solar_mission_control.config.models import AppConfig
from solar_mission_control.domain.telemetry import DstObservation, KpObservation, SolarWindData
from solar_mission_control.nowcasting.features import HourlyFeatureVector
from solar_mission_control.nowcasting.onnx_export import export_linear_dst_onnx, export_mlp_dst_onnx
from solar_mission_control.nowcasting.onnx_model import (
    DST_MAX_NT,
    DST_MIN_NT,
    OnnxNowcastMember,
    build_onnx_feature_vector,
)
from solar_mission_control.nowcasting.shadow import ShadowCandidateSpec, ShadowEvaluator
from solar_mission_control.processing.l1_selection import L1SourceSelection

HAS_ORT = importlib.util.find_spec("onnxruntime") is not None


class _FakeSession:
    def __init__(self, val: float) -> None:
        self._val = val

    def get_inputs(self):  # type: ignore[no-untyped-def]
        return [SimpleNamespace(name="features", shape=["batch", 6])]

    def run(self, _out_names, feed):  # type: ignore[no-untyped-def]
        return [np.array([[self._val]], dtype=np.float32)]


class TestOnnxNowcast(unittest.TestCase):
    def test_missing_file_fails_closed(self) -> None:
        member = OnnxNowcastMember(Path("does_not_exist_model.onnx"))
        self.assertFalse(member.available)
        self.assertIsNone(member.sha256)
        self.assertIsNone(member.predict([0.0] * 6))
        meta = member.metadata()
        self.assertFalse(meta["available"])
        self.assertIn("not found", str(meta["error"]).lower())

    def test_guards_reject_nan_mismatch_and_clamp_bounds(self) -> None:
        member = OnnxNowcastMember(Path("does_not_exist_model.onnx"))
        member._session = _FakeSession(-25.125)
        member.input_name = "features"
        member.expected_input_dim = 6

        self.assertEqual(member.predict([1.0, 2.0, 3.0, 4.0, 5.0, 6.0]), -25.12)
        self.assertIsNone(member.predict([1.0, 2.0, 3.0]))  # wrong dimension
        self.assertIsNone(member.predict([1.0, float("nan"), 3.0, 4.0, 5.0, 6.0]))
        self.assertIsNone(member.predict([1.0, float("inf"), 3.0, 4.0, 5.0, 6.0]))

        member._session = _FakeSession(float("nan"))
        self.assertIsNone(member.predict([1.0] * 6))

        member._session = _FakeSession(-9999.0)
        self.assertEqual(member.predict([1.0] * 6), DST_MIN_NT)

        member._session = _FakeSession(500.0)
        self.assertEqual(member.predict([1.0] * 6), DST_MAX_NT)

    def test_build_onnx_feature_vector_6_and_11(self) -> None:
        vec = HourlyFeatureVector(
            hour=datetime(2026, 12, 5, 0, 0, tzinfo=timezone.utc),
            feature_available_at=datetime(2026, 12, 5, 0, 0, tzinfo=timezone.utc),
            speed_kms=520.0,
            density_cc=8.0,
            bz_nt=-9.0,
            by_nt=2.0,
            pdyn_npa=3.6,
            ey_mv_m=4.68,
            newell=12500.0,
            dst_nt=-38.0,
            kp=5.0,
            southward_bz5_hours_6h=4.0,
            southward_bz10_hours_6h=1.0,
            cum_newell_6h=42000.0,
            cum_ey_pos_6h=14.5,
            speed_std_6h=35.2,
        )
        v6 = build_onnx_feature_vector(vec, 3, expected_dim=6)
        self.assertEqual(v6, [-38.0, 4.68, 12500.0, 520.0, 3.6, 3.0])

        v11 = build_onnx_feature_vector(vec, 3, expected_dim=11)
        self.assertEqual(len(v11), 11)
        self.assertEqual(v11[6:], [4.0, 1.0, 42000.0, 14.5, 35.2])

    @unittest.skipUnless(HAS_ORT, "onnxruntime not installed")
    def test_real_onnx_linear_and_mlp_export_inference_and_shadow(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            w6 = [0.8, -1.5, -0.0005, -0.02, -1.0, -0.5]
            b6 = -2.0
            p6 = export_linear_dst_onnx(w6, b6, td_path / "lin6.onnx")
            m6 = OnnxNowcastMember(p6)
            self.assertTrue(m6.available)
            self.assertEqual(m6.expected_input_dim, 6)
            self.assertEqual(len(str(m6.sha256)), 64)
            x6 = [-30.0, 2.0, 4000.0, 450.0, 2.0, 3.0]
            expected6 = round(float(np.dot(x6, w6) + b6), 2)
            self.assertAlmostEqual(float(m6.predict(x6) or 0.0), expected6, places=2)

            w11 = [0.7, -1.2, -0.0004, -0.01, -0.8, -0.4, -1.5, -2.0, -0.0001, -0.3, -0.02]
            b11 = -1.5
            p11 = export_linear_dst_onnx(w11, b11, td_path / "lin11.onnx")
            m11 = OnnxNowcastMember(p11)
            self.assertTrue(m11.available)
            self.assertEqual(m11.expected_input_dim, 11)

            rng = np.random.default_rng(7)
            w1 = rng.normal(0.0, 0.01, size=(11, 8)).astype(np.float32)
            b1 = np.zeros(8, dtype=np.float32)
            w2 = rng.normal(0.0, 0.1, size=(8, 1)).astype(np.float32)
            b2 = np.array([-20.0], dtype=np.float32)
            p_mlp = export_mlp_dst_onnx(w1, b1, w2, b2, td_path / "mlp11.onnx")
            m_mlp = OnnxNowcastMember(p_mlp)
            self.assertTrue(m_mlp.available)
            self.assertEqual(m_mlp.expected_input_dim, 11)
            x11 = np.array([-35.0, 3.0, 5000.0, 500.0, 3.0, 1.0, 3.0, 1.0, 12000.0, 6.0, 25.0], dtype=np.float32)
            np_mlp = float((np.maximum(0.0, x11 @ w1 + b1) @ w2 + b2).ravel()[0])
            self.assertAlmostEqual(float(m_mlp.predict(x11.tolist()) or 0.0), round(np_mlp, 2), places=2)

            t0 = datetime(2026, 12, 4, 0, 0, tzinfo=timezone.utc)
            sw = [SolarWindData(t0 + timedelta(hours=i), 480.0, 6.0, 1e5, -6.0, 2.0, 6.4, source="DSCOVR", active=True) for i in range(12)]
            dst = [DstObservation(t0 + timedelta(hours=i), -28.0) for i in range(12)]
            kp = [KpObservation(t0 + timedelta(hours=i), 4.0) for i in range(12)]
            evaluator = ShadowEvaluator(
                AppConfig(),
                [
                    ShadowCandidateSpec("smc_onnx_only", "6.2.0", "onnx", "ONNX only", "onnx_only"),
                    ShadowCandidateSpec("smc_phys_onnx", "6.2.0", "blend", "Phys+ONNX", "phys_onnx"),
                ],
            )
            res = evaluator.evaluate_step(
                solar_wind=sw,
                dst=dst,
                kp=kp,
                l1_selection=L1SourceSelection("DSCOVR", "primary", "fleet_recommended"),
                onnx_member=m11,
                reference_time=t0 + timedelta(hours=11),
            )
            self.assertEqual(res[0]["fallback_mode"], "single_member_onnx")
            self.assertEqual(res[1]["fallback_mode"], "phys_onnx_blend")
            self.assertTrue(res[0]["issuance"].available)
            self.assertTrue(res[1]["issuance"].available)
