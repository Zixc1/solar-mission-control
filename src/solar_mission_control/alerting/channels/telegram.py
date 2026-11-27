"""Telegram Bot API alert channel."""

from __future__ import annotations

from typing import Any, Dict, Optional

from solar_mission_control.alerting.channels.base import AlertChannel, format_incident_message
from solar_mission_control.domain.incidents import AlertIncident


class TelegramChannel(AlertChannel):
    name = "telegram"

    def __init__(self, bot_token: str, chat_id: str) -> None:
        self._bot_token = bot_token
        self._chat_id = chat_id

    @property
    def target_url(self) -> str:
        return f"https://api.telegram.org/bot{self._bot_token}/sendMessage"

    def build_payload(self, incident: AlertIncident, score: Optional[float] = None) -> Dict[str, Any]:
        return {
            "chat_id": self._chat_id,
            "text": format_incident_message(incident, score),
            "disable_web_page_preview": True,
        }
