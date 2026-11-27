"""Configuration loader supporting TOML, JSON, environment variables, and CLI overrides."""

from __future__ import annotations

import json
import os
import tomllib
from pathlib import Path
from typing import Any, Dict, Mapping, Optional

from solar_mission_control.config.defaults import DEFAULT_CONFIG
from solar_mission_control.config.environment import read_environment_overrides
from solar_mission_control.config.models import (
    AcquisitionConfig,
    AlertingConfig,
    AppConfig,
    GeneralConfig,
    L1PolicyConfig,
    NowcastingConfig,
    PublicationConfig,
    RiskConfig,
    ServiceConfig,
)
from solar_mission_control.config.precedence import merge_layers
from solar_mission_control.config.validation import validate_config
from solar_mission_control.core.exceptions import ConfigurationError


def read_config_file(path: Path) -> Dict[str, Any]:
    """Parse a TOML or JSON configuration file."""
    if not path.is_file():
        raise ConfigurationError(f"Configuration file not found: {path}")
    suffix = path.suffix.lower()
    raw_bytes = path.read_bytes()
    try:
        if suffix == ".toml":
            data = tomllib.loads(raw_bytes.decode("utf-8"))
        elif suffix == ".json":
            data = json.loads(raw_bytes.decode("utf-8"))
        else:
            raise ConfigurationError(f"Unsupported configuration file format: {path.suffix}")
    except ConfigurationError:
        raise
    except Exception as exc:
        raise ConfigurationError(f"Failed to parse config file {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigurationError("Configuration file root must be a table/object")
    return data


def build_app_config(raw: Mapping[str, Any]) -> AppConfig:
    """Instantiate typed immutable ``AppConfig`` from merged dictionaries."""
    risk_raw = dict(raw.get("risk", {}))
    if "required_components" in risk_raw:
        risk_raw["required_components"] = tuple(risk_raw["required_components"])
    if "context_only_components" in risk_raw:
        risk_raw["context_only_components"] = tuple(risk_raw["context_only_components"])

    nowcast_raw = dict(raw.get("nowcasting", {}))
    if "horizons_hours" in nowcast_raw:
        nowcast_raw["horizons_hours"] = tuple(int(h) for h in nowcast_raw["horizons_hours"])

    try:
        cfg = AppConfig(
            general=GeneralConfig(**raw.get("general", {})),
            acquisition=AcquisitionConfig(**raw.get("acquisition", {})),
            l1_policy=L1PolicyConfig(**raw.get("l1_policy", {})),
            risk=RiskConfig(**risk_raw),
            nowcasting=NowcastingConfig(**nowcast_raw),
            publication=PublicationConfig(**raw.get("publication", {})),
            alerting=AlertingConfig(**raw.get("alerting", {})),
            service=ServiceConfig(**raw.get("service", {})),
        )
    except TypeError as exc:
        raise ConfigurationError(f"Unknown or invalid configuration field: {exc}") from exc

    validate_config(cfg)
    return cfg


def load_config(
    config_path: Optional[str | Path] = None,
    cli_overrides: Optional[Mapping[str, Any]] = None,
    env: Optional[Mapping[str, str]] = None,
) -> AppConfig:
    """Load, merge (defaults < file < env < CLI), and validate configuration."""
    env_map = os.environ if env is None else env
    resolved_path = config_path or env_map.get("SMC_CONFIG_FILE")
    file_layer: Dict[str, Any] = {}
    if resolved_path:
        file_layer = read_config_file(Path(resolved_path))
    env_layer = read_environment_overrides(env_map)
    merged = merge_layers([DEFAULT_CONFIG, file_layer, env_layer, cli_overrides or {}])
    return build_app_config(merged)
