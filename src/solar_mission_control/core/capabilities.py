"""Optional runtime dependency capability detection (no side effects)."""

from __future__ import annotations

import importlib.util
import platform
import sys
from dataclasses import dataclass, asdict
from typing import Dict

from solar_mission_control.version import VERSION


OPTIONAL_MODULES = (
    "numpy",
    "pandas",
    "matplotlib",
    "PIL",
    "plotly",
    "reportlab",
    "requests",
    "aiohttp",
    "astropy",
    "sunpy",
    "onnxruntime",
    "cdasws",
    "pyspedas",
    "fastapi",
    "uvicorn",
    "pydantic",
    "jsonschema",
    "opentelemetry",
)


def has_module(name: str) -> bool:
    """Return True if a Python module can be located without importing it."""
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, AttributeError, ValueError):
        return False


@dataclass(frozen=True)
class RuntimeCapabilities:
    version: str
    python_version: str
    platform: str
    modules: Dict[str, bool]

    @property
    def has_plotting(self) -> bool:
        return bool(self.modules.get("matplotlib"))

    @property
    def has_async_http(self) -> bool:
        return bool(self.modules.get("aiohttp"))

    @property
    def has_fastapi(self) -> bool:
        return bool(self.modules.get("fastapi"))

    @property
    def has_sunpy(self) -> bool:
        return bool(self.modules.get("sunpy"))

    @property
    def has_onnx(self) -> bool:
        return bool(self.modules.get("onnxruntime"))

    @property
    def has_otel(self) -> bool:
        return bool(self.modules.get("opentelemetry"))

    def to_dict(self) -> Dict[str, object]:
        return asdict(self)


def detect_capabilities() -> RuntimeCapabilities:
    """Inspect installed optional packages without triggering network calls."""
    return RuntimeCapabilities(
        version=VERSION,
        python_version=sys.version.split()[0],
        platform=platform.platform(),
        modules={name: has_module(name) for name in OPTIONAL_MODULES},
    )
