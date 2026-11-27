"""High-level alert dispatcher uniting incident rules, lifecycle, and isolated delivery."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from solar_mission_control.alerting.channels import (
    AlertChannel,
    DiscordChannel,
    GenericWebhookChannel,
    PagerDutyChannel,
    SlackChannel,
    TelegramChannel,
)
from solar_mission_control.alerting.dead_letter import DeadLetterManager
from solar_mission_control.alerting.delivery_worker import DeliveryWorker, DispatchBatchOutcome, TransportPostFn, default_http_post
from solar_mission_control.alerting.incident_manager import IncidentManager
from solar_mission_control.alerting.rules import evaluate_snapshot_signals
from solar_mission_control.config.models import AlertingConfig
from solar_mission_control.domain.incidents import AlertIncident
from solar_mission_control.domain.snapshots import ReportSnapshot, unfreeze_value
from solar_mission_control.storage.delivery_repository import DeliveryRepository
from solar_mission_control.storage.incident_repository import IncidentRepository


def build_channels_from_config(cfg: AlertingConfig) -> List[AlertChannel]:
    channels: List[AlertChannel] = []
    if cfg.webhook_url:
        channels.append(GenericWebhookChannel(cfg.webhook_url))
    if cfg.discord_webhook:
        channels.append(DiscordChannel(cfg.discord_webhook))
    if cfg.slack_webhook:
        channels.append(SlackChannel(cfg.slack_webhook))
    if cfg.telegram_bot_token and cfg.telegram_chat_id:
        channels.append(TelegramChannel(cfg.telegram_bot_token, cfg.telegram_chat_id))
    if cfg.pagerduty_routing_key:
        channels.append(PagerDutyChannel(cfg.pagerduty_routing_key))
    return channels


class AlertDispatcher:
    """Evaluates snapshots against incident lifecycle and dispatches independently per channel."""

    def __init__(
        self,
        config: AlertingConfig,
        incident_repo: IncidentRepository,
        delivery_repo: DeliveryRepository,
        post_fn: TransportPostFn = default_http_post,
    ) -> None:
        self.config = config
        self.incident_manager = IncidentManager(incident_repo, config)
        self.dead_letter_manager = DeadLetterManager(delivery_repo)
        self.worker = DeliveryWorker(delivery_repo, self.dead_letter_manager, post_fn=post_fn)

    def has_configured_channels(self) -> bool:
        return bool(self.config.configured_channels())

    def process_snapshot(
        self,
        snapshot: ReportSnapshot | Dict[str, Any],
        *,
        dry_run: bool = False,
        extra_channels: Optional[List[AlertChannel]] = None,
    ) -> Dict[str, Any]:
        snap = snapshot.to_dict() if isinstance(snapshot, ReportSnapshot) else unfreeze_value(snapshot)
        score = (snap.get("risk") or {}).get("score")
        signals = evaluate_snapshot_signals(snap, self.config)
        active_incidents, transitions = self.incident_manager.reconcile(signals, current_risk_score=score)

        channels = extra_channels if extra_channels is not None else build_channels_from_config(self.config)
        outcomes: List[Dict[str, Any]] = []
        if self.config.enabled or dry_run or extra_channels is not None:
            for inc in transitions:
                res: DispatchBatchOutcome = self.worker.deliver(inc, channels, score=score, dry_run=dry_run)
                outcomes.append({
                    "incident_id": inc.incident_id,
                    "status": inc.status,
                    "all_sent": res.all_sent,
                    "channels": res.channel_statuses,
                    "errors": res.errors,
                })

        return {
            "active_incidents": [i.to_dict() for i in active_incidents],
            "transitions": [i.to_dict() for i in transitions],
            "dispatches": outcomes,
        }
