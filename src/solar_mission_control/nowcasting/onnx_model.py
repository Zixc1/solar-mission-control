"""Optional ONNX Runtime inference member for registered operational/candidate ML models."""

from __future__ import annotations

from pathlib import Path
from typing import Optional, Sequence

import numpy as np


class OnnxNowcastMember:
    """Safely loads and evaluates an ONNX Dst model if onnxruntime and a model file exist."""

    def __init__(self, model_path: str | Path) -> None:
        self.model_path = Path(model_path)
        self._session = None
        if self.model_path.is_file():
            try:
                import onnxruntime as ort  # type: ignore[import-not-found]
                self._session = ort.InferenceSession(str(self.model_path), providers=["CPUExecutionProvider"])
            except Exception:
                self._session = None

    @property
    def available(self) -> bool:
        return self._session is not None

    def predict(self, feature_vector: Sequence[float]) -> Optional[float]:
        if self._session is None:
            return None
        try:
            inp_name = self._session.get_inputs()[0].name
            arr = np.asarray([list(feature_vector)], dtype=np.float32)
            out = self._session.run(None, {inp_name: arr})
            return round(float(np.asarray(out[0]).ravel()[0]), 2)
        except Exception:
            return None
