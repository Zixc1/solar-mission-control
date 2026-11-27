"""Typed configuration models with secret redaction and stable config hashing."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Tuple

SECRET_CONFIG_FIELDS = frozenset({
    "nasa_api_key",
    "api_token",
    "webhook_url",
    "discord_webhook",
    "slack_webhook",
    "telegram_bot_token",
    "pagerduty_routing_key",
})


@dataclass(frozen=True)
class GeneralConfig:
    profile: str = "standalone"
    runtime_dir: str = "./smc-runtime"
    private_dir: str = ""
    published_dir: str = ""
    log_level: str = "INFO"
    structured_logs: bool = False
    retention_days: int = 90
    raw_archive_enabled: bool = True
    network_timeout_seconds: int = 20

    @property
    def resolved_private_dir(self) -> Path:
        if self.private_dir:
            return Path(self.private_dir).resolve()
        return (Path(self.runtime_dir) / "private").resolve()

    @property
    def resolved_published_dir(self) -> Path:
        if self.published_dir:
            return Path(self.published_dir).resolve()
        return (Path(self.runtime_dir) / "published").resolve()


@dataclass(frozen=True)
class AcquisitionConfig:
    core_interval_seconds: int = 300
    science_interval_seconds: int = 1800
    donki_cooldown_seconds: int = 300
    donki_lookback_days: int = 7
    enable_async: bool = True
    enable_psp: bool = True
    enable_lyra: bool = True
    enable_stereo: bool = True
    enable_sunpy_context: bool = True
    enable_wispr: bool = True
    psp_worker_timeout_seconds: int = 45
    nasa_api_key: str = "DEMO_KEY"


@dataclass(frozen=True)
class L1PolicyConfig:
    observation_policy: str = "swpc_active"
    nowcast_policy: str = "fleet_recommended"
    max_staleness_seconds: int = 3600
    despike_enabled: bool = True


@dataclass(frozen=True)
class RiskConfig:
    required_components: Tuple[str, ...] = ("xray", "protons", "solar_wind", "kp")
    context_only_components: Tuple[str, ...] = ("dst",)
    xray_weight: float = 0.25
    proton_weight: float = 0.20
    geomagnetic_weight: float = 0.30
    solar_wind_weight: float = 0.25
    forecast_blend_weight: float = 0.20
    max_xray_age_seconds: int = 1800
    max_proton_age_seconds: int = 1800
    max_solar_wind_age_seconds: int = 3600
    max_kp_age_seconds: int = 14400
    max_dst_age_seconds: int = 14400


@dataclass(frozen=True)
class NowcastingConfig:
    lookback_days: int = 14
    horizons_hours: Tuple[int, ...] = (1, 3, 6)
    min_training_samples: int = 48
    purge_gap_hours: int = 6
    ensemble_spread_label: str = "member_disagreement_diagnostic_only"
    onnx_model_path: str = ""


@dataclass(frozen=True)
class PublicationConfig:
    write_html: bool = True
    write_json: bool = True
    write_text: bool = True
    write_pdf: bool = True
    write_interactive_timeline: bool = True
    include_plots: bool = True
    include_images: bool = True
    public_artifacts: bool = False
    keep_releases: int = 20


@dataclass(frozen=True)
class AlertingConfig:
    enabled: bool = False
    min_risk_level: str = "ELEVATED"
    cooldown_seconds: int = 1800
    hysteresis_margin: float = 5.0
    stale_expiry_seconds: int = 7200
    dead_letter_max_retries: int = 5
    webhook_url: str = ""
    discord_webhook: str = ""
    slack_webhook: str = ""
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    pagerduty_routing_key: str = ""

    def configured_channels(self) -> List[str]:
        channels: List[str] = []
        if self.webhook_url:
            channels.append("generic")
        if self.discord_webhook:
            channels.append("discord")
        if self.slack_webhook:
            channels.append("slack")
        if self.telegram_bot_token and self.telegram_chat_id:
            channels.append("telegram")
        if self.pagerduty_routing_key:
            channels.append("pagerduty")
        return channels


@dataclass(frozen=True)
class ServiceConfig:
    host: str = "127.0.0.1"
    port: int = 8080
    api_token: str = ""
    cors_origin: str = ""
    max_request_body_bytes: int = 65536
    max_path_length: int = 512
    require_auth_for_artifacts: bool = False


@dataclass(frozen=True)
class AppConfig:
    general: GeneralConfig = field(default_factory=GeneralConfig)
    acquisition: AcquisitionConfig = field(default_factory=AcquisitionConfig)
    l1_policy: L1PolicyConfig = field(default_factory=L1PolicyConfig)
    risk: RiskConfig = field(default_factory=RiskConfig)
    nowcasting: NowcastingConfig = field(default_factory=NowcastingConfig)
    publication: PublicationConfig = field(default_factory=PublicationConfig)
    alerting: AlertingConfig = field(default_factory=AlertingConfig)
    service: ServiceConfig = field(default_factory=ServiceConfig)

    def to_dict(self, redacted: bool = True) -> Dict[str, Any]:
        raw = asdict(self)
        if not redacted:
            return raw
        return _redact_dict(raw)

    def configuration_hash(self) -> str:
        """Deterministic SHA-256 hash of science/risk/nowcast/policy settings (excludes secrets)."""
        scientific_subset = {
            "l1_policy": asdict(self.l1_policy),
            "risk": asdict(self.risk),
            "nowcasting": asdict(self.nowcasting),
        }
        canonical = json.dumps(scientific_subset, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _redact_dict(obj: Any) -> Any:
    if isinstance(obj, dict):
        result: Dict[str, Any] = {}
        for k, v in obj.items():
            if k in SECRET_CONFIG_FIELDS and v:
                result[k] = "[REDACTED]"
            else:
                result[k] = _redact_dict(v)
        return result
    if isinstance(obj, (list, tuple)):
        return [_redact_dict(item) for item in obj]
    return obj
