"""Validates dist/solar_mission_control.py in an isolated directory without src/ on PYTHONPATH."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def validate() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    bundle = repo_root / "dist" / "solar_mission_control.py"
    manifest_path = repo_root / "dist" / "release_manifest.json"

    if not bundle.is_file() or not manifest_path.is_file():
        raise SystemExit("dist/solar_mission_control.py or release_manifest.json missing; run build_standalone.py first")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    actual_sha = hashlib.sha256(bundle.read_bytes()).hexdigest()
    if actual_sha != manifest["bundle_sha256"]:
        raise SystemExit(f"Manifest SHA-256 mismatch: expected {manifest['bundle_sha256']}, got {actual_sha}")

    with tempfile.TemporaryDirectory(prefix="smc_dist_val_") as tmp:
        isolated = Path(tmp) / "solar_mission_control.py"
        shutil.copy2(bundle, isolated)
        env = dict(os.environ)
        env.pop("PYTHONPATH", None)

        for args in (
            ["health"],
            ["simulate", "--scenario", "nominal"],
            ["simulate", "--scenario", "goes_partial_channels"],
        ):
            proc = subprocess.run(
                [sys.executable, str(isolated), *args],
                cwd=tmp,
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            if proc.returncode != 0:
                raise SystemExit(f"Standalone check failed for {args}: {proc.stderr}\n{proc.stdout}")

    print(f"Standalone distribution validated cleanly (sha256={actual_sha[:16]})")


if __name__ == "__main__":
    validate()
