import os
import tempfile
import unittest
from pathlib import Path

from tests import conftest  # noqa: F401
from solar_mission_control.api.static_artifacts import resolve_published_artifact
from solar_mission_control.core.exceptions import SecurityPolicyError
from solar_mission_control.publication.artifact_policy import ArtifactPolicy


class TestStaticArtifactPolicy(unittest.TestCase):
    def test_private_directory_and_outside_paths_strictly_blocked(self):
        with tempfile.TemporaryDirectory() as td:
            priv = Path(td) / "private"
            pub = Path(td) / "published"
            priv.mkdir()
            (pub / "static").mkdir(parents=True)
            secret = priv / "secret.db"
            secret.write_text("SECRET", encoding="utf-8")
            (pub / "static" / "ok.css").write_text("body{}", encoding="utf-8")
            (pub / "releases" / "r1").mkdir(parents=True)
            (pub / "releases" / "r1" / "report.txt").write_text("REPORT", encoding="utf-8")

            policy = ArtifactPolicy(private_dir=priv, published_dir=pub, public_artifacts=False)
            with self.assertRaises(SecurityPolicyError):
                policy.assert_within_published(secret)

            st_ok, p_ok, _ = resolve_published_artifact(policy, "/static/ok.css", authenticated=False)
            self.assertEqual(st_ok, 200)
            self.assertTrue(p_ok.is_file())

            # Non-public artifact denies unauthenticated reads on /releases/
            st_deny, _, _ = resolve_published_artifact(policy, "/releases/r1/report.txt", authenticated=False)
            self.assertEqual(st_deny, 403)
            st_allow, _, _ = resolve_published_artifact(policy, "/releases/r1/report.txt", authenticated=True)
            self.assertEqual(st_allow, 200)
