"""Execution run context passed cleanly across orchestration stages."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

from solar_mission_control.config.models import AppConfig


@dataclass
class RunContext:
    run_id: str
    started_at: datetime
    config: AppConfig
    private_dir: Path
    published_dir: Path
    input_manifest: Dict[str, Any] = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)
