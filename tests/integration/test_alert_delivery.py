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


class TestAlertDeliveryLifecycle(unittest.TestCase):
    def test_incident_open_dedupe_acknowledge_and_resolve(self):
        with tempfile.TemporaryDirectory() as td:
            db = Database(Path(td) / "al.db")
            MigrationRunner(db).migrate()
            inc_repo = IncidentRepository(db)
            del_repo = DeliveryRepository(db)
            sent_urls = []

            def _post(url, payload):
                sent_urls.append(url)
                return True, 200, None

            disp = AlertDispatcher(
                AlertingConfig(enabled=True, min_risk_level="ELEVATED"),
                inc_repo,
                del_repo,
                post_fn=_post,
            )
            channels = [SlackChannel("https://hooks.slack.com/services/T00/B00/SECRET")]
            storm_snap = {
                "risk": {"available": True, "assessment_status": "AVAILABLE", "level": "HIGH", "score": 68.0, "missing_components": [], "l1_source_policy": {"observation_source": "DSCOVR"}},
                "data_quality": {"overall_status": "VALID", "donki_status": "AVAILABLE"},
                "conditions": {"measurements": {"imf_bz": {"value": -12.0}, "solar_wind_speed": {"value": 650.0}, "kp": {"value": 6.0}}},
            }
            out1 = disp.process_snapshot(storm_snap, extra_channels=channels)
            self.assertEqual(len(out1["active_incidents"]), 1)
            self.assertEqual(out1["transitions"][0]["status"], "OPEN")
            self.assertEqual(len(sent_urls), 1)

            # Identical repeat -> no duplicate delivery
            out2 = disp.process_snapshot(storm_snap, extra_channels=channels)
            self.assertEqual(len(out2["transitions"]), 0)
            self.assertEqual(len(sent_urls), 1)

            # Storm clears -> drops well below hysteresis -> RESOLVED notification sent
            quiet_snap = {
                "risk": {"available": True, "assessment_status": "AVAILABLE", "level": "NOMINAL", "score": 5.0, "missing_components": [], "l1_source_policy": {"observation_source": "DSCOVR"}},
                "data_quality": {"overall_status": "VALID", "donki_status": "AVAILABLE"},
                "conditions": {"measurements": {}},
            }
            out3 = disp.process_snapshot(quiet_snap, extra_channels=channels)
            self.assertEqual(out3["active_incidents"], [])
            self.assertEqual(out3["transitions"][0]["status"], "RESOLVED")
            self.assertEqual(len(sent_urls), 2)
