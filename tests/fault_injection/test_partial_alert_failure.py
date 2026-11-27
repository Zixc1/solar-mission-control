import tempfile
import unittest
from pathlib import Path

from tests import conftest  # noqa: F401
from solar_mission_control.alerting.channels import DiscordChannel, SlackChannel
from solar_mission_control.alerting.dispatcher import AlertDispatcher
from solar_mission_control.config.models import AlertingConfig
from solar_mission_control.storage.database import Database
from solar_mission_control.storage.delivery_repository import DeliveryRepository
from solar_mission_control.storage.incident_repository import IncidentRepository
from solar_mission_control.storage.migration_runner import MigrationRunner


class _BrokenBuildChannel(DiscordChannel):
    name = "broken"

    def build_payload(self, incident, score=None):
        raise RuntimeError("builder exploded")


class TestPartialAlertFailure(unittest.TestCase):
    def test_one_failed_channel_never_suppresses_others_and_dead_letter_replays(self):
        with tempfile.TemporaryDirectory() as td:
            db = Database(Path(td) / "pf.db")
            MigrationRunner(db).migrate()
            slack_sent = []

            def _post(url, payload):
                if "discord.com" in url:
                    return False, 500, "HTTP 500"
                slack_sent.append(url)
                return True, 200, None

            disp = AlertDispatcher(AlertingConfig(enabled=True), IncidentRepository(db), DeliveryRepository(db), post_fn=_post)
            snap = {
                "risk": {"available": True, "assessment_status": "AVAILABLE", "level": "HIGH", "score": 70.0, "missing_components": [], "l1_source_policy": {"observation_source": "ACE"}},
                "data_quality": {"overall_status": "VALID", "donki_status": "AVAILABLE"},
                "conditions": {"measurements": {}},
            }
            channels = [
                _BrokenBuildChannel("https://discord.com/api/webhooks/1/tok"),
                SlackChannel("https://hooks.slack.com/services/T1/B1/KEY1"),
            ]
            out = disp.process_snapshot(snap, extra_channels=channels)
            self.assertEqual(len(slack_sent), 1)
            self.assertFalse(out["dispatches"][0]["all_sent"])

            pending_dl = disp.dead_letter_manager.list_pending()
            self.assertEqual(len(pending_dl), 1)
            replayed_ok = disp.dead_letter_manager.replay(
                pending_dl[0].dead_letter_id,
                operator="oncall-eng",
                send_fn=lambda ch, p: True,
            )
            self.assertTrue(replayed_ok)
            self.assertEqual(disp.dead_letter_manager.list_pending(), [])
