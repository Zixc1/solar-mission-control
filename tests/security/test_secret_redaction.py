import unittest

from tests import conftest  # noqa: F401
from solar_mission_control.alerting.audit import redact_alert_target, sanitize_alert_payload
from solar_mission_control.core.logging_config import redact_secrets


class TestSecretRedaction(unittest.TestCase):
    def test_urls_tokens_and_routing_keys_redacted(self):
        slack = "https://hooks.slack.com/services/T123/B456/SECRETTOKEN"
        self.assertNotIn("SECRETTOKEN", redact_alert_target(slack))
        self.assertNotIn("SECRETTOKEN", redact_secrets(f"Posting to {slack}"))
        sanitized = sanitize_alert_payload({"routing_key": "pd_super_secret", "message": "ok"})
        self.assertEqual(sanitized["routing_key"], "[REDACTED]")
