"""Configuration invariants and security boundary validation."""

from __future__ import annotations

import ipaddress
import math
from pathlib import Path
from typing import List

from solar_mission_control.config.models import AppConfig
from solar_mission_control.core.exceptions import ConfigurationError

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def is_loopback_host(host: str) -> bool:
    """Return True if ``host`` resolves statically to a loopback address."""
    normalized = (host or "").strip().lower()
    if normalized in LOOPBACK_HOSTS:
        return True
    try:
        return ipaddress.ip_address(normalized).is_loopback
    except ValueError:
        return False


def validate_config(cfg: AppConfig) -> List[str]:
    """Validate configuration invariants; raise ConfigurationError on violations."""
    errors: List[str] = []

    if cfg.general.profile not in {"standalone", "service"}:
        errors.append(f"general.profile must be 'standalone' or 'service', got {cfg.general.profile!r}")

    if cfg.general.retention_days < 1:
        errors.append("general.retention_days must be >= 1")

    if cfg.general.network_timeout_seconds < 1 or cfg.general.network_timeout_seconds > 300:
        errors.append("general.network_timeout_seconds must be in [1, 300]")

    # Risk weight checks
    weights = (
        cfg.risk.xray_weight,
        cfg.risk.proton_weight,
        cfg.risk.geomagnetic_weight,
        cfg.risk.solar_wind_weight,
    )
    if any((not math.isfinite(w)) or w < 0.0 for w in weights):
        errors.append("risk component weights must be finite and non-negative")
    weight_sum = sum(weights)
    if abs(weight_sum - 1.0) > 1e-6:
        errors.append(f"risk component weights must sum to 1.0, got {weight_sum:.6f}")

    if not (0.0 <= cfg.risk.forecast_blend_weight <= 1.0):
        errors.append("risk.forecast_blend_weight must be in [0.0, 1.0]")

    if not cfg.risk.required_components:
        errors.append("risk.required_components must not be empty")

    if cfg.nowcasting.purge_gap_hours < max(cfg.nowcasting.horizons_hours or (1,)):
        errors.append("nowcasting.purge_gap_hours must be >= max(nowcasting.horizons_hours)")

    if cfg.service.port < 0 or cfg.service.port > 65535:
        errors.append("service.port must be in [0, 65535]")

    if not is_loopback_host(cfg.service.host) and not cfg.service.api_token:
        errors.append(
            f"service.host={cfg.service.host!r} is non-loopback and requires a non-empty SMC_API_TOKEN"
        )

    if cfg.service.cors_origin.strip() == "*":
        errors.append("service.cors_origin must not be wildcard '*'")

    if cfg.service.max_request_body_bytes < 1024:
        errors.append("service.max_request_body_bytes must be >= 1024")

    # Enforce private vs published separation
    priv = cfg.general.resolved_private_dir
    pub = cfg.general.resolved_published_dir
    if priv == pub:
        errors.append("general.private_dir and general.published_dir must be separate directories")
    try:
        priv.relative_to(pub)
        errors.append("general.private_dir must never be located inside general.published_dir")
    except ValueError:
        pass

    if errors:
        raise ConfigurationError("; ".join(errors))
    return []
