import unittest

from tests import conftest  # noqa: F401
from solar_mission_control.alerting.channels import DiscordChannel, PagerDutyChannel, SlackChannel, TelegramChannel
from solar_mission_control.domain.incidents import AlertIncident


class TestAlertFormatting(unittest.TestCase):
    def test_incomplete_risk_never_formatted_as_zero_and_all_channels_build(self):
        inc = AlertIncident(
            incident_id="inc1",
            fingerprint="smc:assessment_unavailable",
            kind="assessment_unavailable",
            title="Space Weather Risk Assessment Unavailable",
            status="OPEN",
            scientific_severity=None,
            data_quality_severity="UNAVAILABLE",
            opened_at="2026-05-10T12:00:00+00:00",
            updated_at="2026-05-10T12:00:00+00:00",
            selected_source="DSCOVR",
            measurement_quality="DEGRADED",
            assessment_status="PARTIAL",
            summary="Missing xray",
        )
        for ch in (
            DiscordChannel("https://discord.com/api/webhooks/1/x"),
            SlackChannel("https://hooks.slack.com/services/T/B/X"),
            TelegramChannel("123:abc", "999"),
            PagerDutyChannel("rk_123456"),
        ):
            payload = ch.build_payload(inc, score=None)
            self.assertNotIn("0/100", str(payload))
            self.assertIn("N/A", str(payload))
