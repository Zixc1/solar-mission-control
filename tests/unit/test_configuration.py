import tempfile
import unittest
from pathlib import Path

from tests import conftest  # noqa: F401
from solar_mission_control.config.loader import load_config
from solar_mission_control.core.exceptions import ConfigurationError


class TestConfiguration(unittest.TestCase):
    def test_precedence_and_secret_redaction(self):
        with tempfile.TemporaryDirectory() as td:
            toml_path = Path(td) / "cfg.toml"
            toml_path.write_text(
                '[general]\nruntime_dir = "' + Path(td).as_posix() + '/rt"\n'
                '[alerting]\ndiscord_webhook = "https://discord.com/api/webhooks/1/secret"\n',
                encoding="utf-8",
            )
            cfg = load_config(
                config_path=toml_path,
                env={"SMC_LOG_LEVEL": "DEBUG"},
                cli_overrides={"general": {"log_level": "WARNING"}},
            )
            self.assertEqual(cfg.general.log_level, "WARNING")
            red = cfg.to_dict(redacted=True)
            self.assertEqual(red["alerting"]["discord_webhook"], "[REDACTED]")

    def test_non_loopback_without_token_rejected(self):
        with self.assertRaises(ConfigurationError):
            load_config(env={"SMC_HOST": "0.0.0.0", "SMC_API_TOKEN": ""})

    def test_private_inside_published_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(ConfigurationError):
                load_config(
                    cli_overrides={
                        "general": {
                            "published_dir": f"{td}/pub",
                            "private_dir": f"{td}/pub/priv",
                        }
                    }
                )

    def test_cloud_port_env_fallback(self):
        cfg = load_config(env={"PORT": "9090"})
        self.assertEqual(cfg.service.port, 9090)
        cfg_explicit = load_config(env={"PORT": "9090", "SMC_PORT": "8181"})
        self.assertEqual(cfg_explicit.service.port, 8181)
