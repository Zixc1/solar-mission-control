"""Single-source-of-truth bundler generating dist/solar_mission_control.py from src/."""

from __future__ import annotations

import base64
import hashlib
import io
import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict

RUNNER_TEMPLATE = '''#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Solar Mission Control {version} — Standalone Single-File Distribution
Generated automatically from src/solar_mission_control/ by tools/build_standalone.py.
DO NOT HAND-EDIT THIS FILE; edit modules under src/ and rebuild.

{license_text}
"""

from __future__ import annotations

import base64
import io
import json
import sys
import tempfile
import zipfile
from pathlib import Path

_BUNDLE_VERSION = {version!r}
_BUNDLE_SHA256 = {zip_sha256!r}
_BUNDLE_B64 = (
{b64_chunks}
)


def _bootstrap_bundle() -> Path:
    raw_zip = base64.b64decode(_BUNDLE_B64.encode("ascii"))
    cache_root = Path(tempfile.gettempdir()) / f"smc_standalone_{{_BUNDLE_VERSION}}_{{_BUNDLE_SHA256[:12]}}"
    marker = cache_root / ".extracted.ok"
    if not marker.is_file():
        cache_root.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(io.BytesIO(raw_zip), "r") as zf:
            zf.extractall(cache_root)
        marker.write_text(_BUNDLE_SHA256, encoding="utf-8")
    src_dir = str(cache_root)
    if src_dir not in sys.path:
        sys.path.insert(0, src_dir)
    return cache_root


_BUNDLE_ROOT = _bootstrap_bundle()

from solar_mission_control.cli.main import main  # noqa: E402
from solar_mission_control.core.application import SolarMissionControlApp  # noqa: E402
from solar_mission_control.replay.engine import ReplayEngine  # noqa: E402
from solar_mission_control.replay.scenarios import run_scenario  # noqa: E402


if __name__ == "__main__":
    raise SystemExit(main())
'''


def build_standalone() -> Dict[str, object]:
    repo_root = Path(__file__).resolve().parent.parent
    src_pkg = repo_root / "src" / "solar_mission_control"
    migrations_dir = repo_root / "migrations"
    scenarios_dir = repo_root / "scenarios"
    license_path = repo_root / "LICENSE"
    dist_dir = repo_root / "dist"
    dist_dir.mkdir(parents=True, exist_ok=True)

    file_hashes: Dict[str, str] = {}
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for base, prefix in (
            (src_pkg, "solar_mission_control"),
            (migrations_dir, "migrations"),
            (scenarios_dir, "scenarios"),
        ):
            for p in sorted(base.rglob("*")):
                if p.is_dir() or "__pycache__" in p.parts or p.suffix in {".pyc", ".pyo"}:
                    continue
                rel = f"{prefix}/{p.relative_to(base).as_posix()}"
                data = p.read_bytes()
                file_hashes[rel] = hashlib.sha256(data).hexdigest()
                info = zipfile.ZipInfo(rel, date_time=(2026, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                zf.writestr(info, data)

    zip_bytes = zip_buf.getvalue()
    zip_sha = hashlib.sha256(zip_bytes).hexdigest()
    b64 = base64.b64encode(zip_bytes).decode("ascii")
    chunks = "\n".join(f'    "{b64[i:i+100]}"' for i in range(0, len(b64), 100))

    import re as _re
    ver_file = src_pkg / "version.py"
    ver_match = _re.search(r'^VERSION\s*=\s*"([^"]+)"', ver_file.read_text(encoding="utf-8"), _re.MULTILINE)
    pkg_version = ver_match.group(1) if ver_match else "6.2.0"

    license_text = license_path.read_text(encoding="utf-8").strip() if license_path.is_file() else ""
    out_py = RUNNER_TEMPLATE.format(
        license_text=license_text,
        version=pkg_version,
        zip_sha256=zip_sha,
        b64_chunks=chunks,
    )
    bundle_path = dist_dir / "solar_mission_control.py"
    bundle_path.write_text(out_py, encoding="utf-8")
    bundle_sha = hashlib.sha256(bundle_path.read_bytes()).hexdigest()

    manifest = {
        "version": pkg_version,
        "built_at": datetime.now(timezone.utc).isoformat(),
        "bundle_file": "dist/solar_mission_control.py",
        "bundle_sha256": bundle_sha,
        "archive_sha256": zip_sha,
        "source_file_count": len(file_hashes),
        "source_files": file_hashes,
    }
    manifest_path = dist_dir / "release_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Built {bundle_path} ({bundle_path.stat().st_size} bytes) from {len(file_hashes)} source files")
    return manifest


if __name__ == "__main__":
    build_standalone()
