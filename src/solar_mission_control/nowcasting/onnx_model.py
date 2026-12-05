"""Optional ONNX Runtime inference member for registered operational/candidate ML models."""

from __future__ import annotations

import hashlib
import math
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

DST_MIN_NT = -600.0
DST_MAX_NT = 100.0

ONNX_FEATURES_6 = (
    "dst_nt",
    "ey_mv_m",
    "newell_coupling",
    "speed_kms",
    "pdyn_npa",
    "horizon_hours",
)

ONNX_FEATURES_11 = ONNX_FEATURES_6 + (
    "southward_bz5_hours_6h",
    "southward_bz10_hours_6h",
    "cum_newell_6h",
    "cum_ey_pos_6h",
    "speed_std_6h",
)


def build_onnx_feature_vector(
    latest: Any,
    horizon_hours: int,
    *,
    expected_dim: Optional[int] = None,
) -> List[float]:
    """Build the 6-feature baseline or 11-feature dynamic coupling vector for ONNX inference."""
    base = [
        float(getattr(latest, "dst_nt")),
        float(getattr(latest, "ey_mv_m")),
        float(getattr(latest, "newell")),
        float(getattr(latest, "speed_kms")),
        float(getattr(latest, "pdyn_npa")),
        float(horizon_hours),
    ]
    if expected_dim == 11:
        base.extend([
            float(getattr(latest, "southward_bz5_hours_6h", 0.0)),
            float(getattr(latest, "southward_bz10_hours_6h", 0.0)),
            float(getattr(latest, "cum_newell_6h", 0.0)),
            float(getattr(latest, "cum_ey_pos_6h", 0.0)),
            float(getattr(latest, "speed_std_6h", 0.0)),
        ])
    return base


class OnnxNowcastMember:
    """Safely loads and evaluates an ONNX Dst model with NaN/bounds guards and SHA-256 provenance."""

    def __init__(self, model_path: str | Path) -> None:
        self.model_path = Path(model_path)
        self._session: Any = None
        self.sha256: Optional[str] = None
        self.input_name: Optional[str] = None
        self.expected_input_dim: Optional[int] = None
        self.load_error: Optional[str] = None

        if not self.model_path.is_file():
            self.load_error = f"ONNX model not found: {self.model_path}"
            return

        try:
            self.sha256 = hashlib.sha256(self.model_path.read_bytes()).hexdigest()
        except Exception as exc:
            self.load_error = f"{type(exc).__name__}: {exc}"
            return

        try:
            import onnxruntime as ort  # type: ignore[import-not-found]

            self._session = ort.InferenceSession(str(self.model_path), providers=["CPUExecutionProvider"])
            inputs = self._session.get_inputs()
            if inputs:
                self.input_name = str(inputs[0].name)
                shape = getattr(inputs[0], "shape", None) or ()
                if len(shape) >= 2 and isinstance(shape[1], int) and shape[1] > 0:
                    self.expected_input_dim = int(shape[1])
        except Exception as exc:
            self._session = None
            self.load_error = f"{type(exc).__name__}: {exc}"

    @property
    def available(self) -> bool:
        return self._session is not None

    def metadata(self) -> Dict[str, Any]:
        """Return JSON-safe provenance metadata for the loaded ONNX model."""
        return {
            "available": self.available,
            "model_path": str(self.model_path),
            "sha256": self.sha256,
            "input_name": self.input_name,
            "expected_input_dim": self.expected_input_dim,
            "error": self.load_error,
        }

    def predict(self, feature_vector: Sequence[float]) -> Optional[float]:
        if self._session is None:
            return None
        if self.expected_input_dim is not None and len(feature_vector) != self.expected_input_dim:
            return None
        try:
            arr = np.asarray([list(feature_vector)], dtype=np.float32)
            if not np.all(np.isfinite(arr)):
                return None
            inp_name = self.input_name or self._session.get_inputs()[0].name
            out = self._session.run(None, {inp_name: arr})
            val = float(np.asarray(out[0]).ravel()[0])
            if not math.isfinite(val):
                return None
            clamped = max(DST_MIN_NT, min(DST_MAX_NT, val))
            return round(clamped, 2)
        except Exception:
            return None

    def predict_from_vector(self, latest: Any, horizon_hours: int) -> Optional[float]:
        """Build the matching 6- or 11-feature vector from ``HourlyFeatureVector`` and run inference."""
        if not self.available:
            return None
        vec = build_onnx_feature_vector(latest, horizon_hours, expected_dim=self.expected_input_dim)
        return self.predict(vec)
