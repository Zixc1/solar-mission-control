"""Generates deterministic SQLite replay fixtures and expected manifests for testing."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict

from solar_mission_control.domain.telemetry import DstObservation, KpObservation, ProtonData, SolarWindData, XRayData
from solar_mission_control.replay.engine import ReplayEngine
from solar_mission_control.storage.database import Database
from solar_mission_control.storage.migration_runner import MigrationRunner
from solar_mission_control.storage.observation_versions import ObservationVersionRepository
from solar_mission_control.storage.telemetry_repository import TelemetryRepository


def create_replay_fixture(out_dir: str | Path) -> Dict[str, Any]:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    db_path = out / "fixture_telemetry.db"
    db = Database(db_path)
    MigrationRunner(db).migrate()

    at = datetime(2026, 5, 10, 12, 0, tzinfo=timezone.utc)
    tel = TelemetryRepository(db)
    ver = ObservationVersionRepository(db)

    tel.save_xray([XRayData(at - timedelta(minutes=2), 1e-7, 1.2e-6, "GOES-18", retrieved_at=at.isoformat())])
    tel.save_protons([ProtonData(at - timedelta(minutes=3), 0.3, 0.1, 0.05, "GOES-18", retrieved_at=at.isoformat())])
    tel.save_solar_wind([
        SolarWindData(at - timedelta(minutes=m), 430.0, 5.0, 1e5, -2.5, 1.0, 5.0, source="DSCOVR", active=True, retrieved_at=at.isoformat())
        for m in range(1, 28 * 60)
    ])
    kps = [
        KpObservation(at - timedelta(hours=3 * k), 2.0, first_seen_at=(at - timedelta(hours=3 * k) + timedelta(minutes=10)).isoformat())
        for k in range(1, 10)
    ]
    tel.save_kp(kps)
    ver.save_kp_versions(kps)
    dsts = [
        DstObservation(at - timedelta(hours=k), -15.0 - 0.5 * k, first_seen_at=(at - timedelta(hours=k) + timedelta(minutes=5)).isoformat())
        for k in range(1, 30)
    ]
    tel.save_dst(dsts)
    ver.save_dst_versions(dsts)

    result = ReplayEngine().replay_at(db_path, at)
    manifest = {"simulated_at": at.isoformat(), "assessment_hash": result.assessment_hash}
    (out / "expected_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


if __name__ == "__main__":
    out_default = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "replay_runs"
    print(json.dumps(create_replay_fixture(out_default), indent=2))
