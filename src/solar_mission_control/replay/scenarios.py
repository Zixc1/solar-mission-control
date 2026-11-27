"""Offline TOML outage and anomaly scenario simulator (`smc simulate --scenario <name>`)."""

from __future__ import annotations

import tempfile
import tomllib
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from solar_mission_control.config.models import AppConfig
from solar_mission_control.core.clock import fixed_clock
from solar_mission_control.core.exceptions import ReplayError
from solar_mission_control.domain.enums import ProductStatus, ReplayPolicy, TransportStatus
from solar_mission_control.domain.telemetry import (
    DstObservation,
    KpObservation,
    ProtonData,
    SolarWindData,
    XRayData,
)
from solar_mission_control.processing.finite_numbers import MISSING
from solar_mission_control.providers.donki.health import classify_donki_health
from solar_mission_control.providers.product_result import ProductResult
from solar_mission_control.replay.comparison import compare_assessments
from solar_mission_control.replay.engine import ReplayEngine
from solar_mission_control.storage.database import Database
from solar_mission_control.storage.migration_runner import MigrationRunner
from solar_mission_control.storage.observation_versions import ObservationVersionRepository
from solar_mission_control.storage.telemetry_repository import TelemetryRepository


def _scenarios_dir() -> Path:
    here = Path(__file__).resolve()
    candidates = [parent / "scenarios" for parent in here.parents]
    candidates.extend([Path.cwd() / "scenarios", Path("/app/scenarios")])
    for cand in candidates:
        if cand.is_dir():
            return cand
    raise ReplayError("Could not locate scenarios/ directory")


def list_scenarios(scenarios_dir: Optional[Path] = None) -> List[str]:
    sdir = scenarios_dir or _scenarios_dir()
    return sorted(p.stem for p in sdir.glob("*.toml"))


def load_scenario(name: str, scenarios_dir: Optional[Path] = None) -> Dict[str, Any]:
    sdir = scenarios_dir or _scenarios_dir()
    norm = name.replace("-", "_").strip()
    path = sdir / f"{norm}.toml"
    if not path.is_file():
        raise ReplayError(f"Unknown scenario {name!r}. Available: {', '.join(list_scenarios(sdir))}")
    return tomllib.loads(path.read_text(encoding="utf-8"))


def run_scenario(
    name: str,
    *,
    config: Optional[AppConfig] = None,
    scenarios_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Execute a built-in deterministic offline scenario and verify its expected invariants."""
    spec = load_scenario(name, scenarios_dir=scenarios_dir)
    scenario_id = spec["scenario"]["id"]
    at = datetime(2026, 5, 10, 12, 0, tzinfo=timezone.utc)
    cfg = config or AppConfig()

    with tempfile.TemporaryDirectory(prefix=f"smc_sim_{scenario_id}_") as tmp:
        db_path = Path(tmp) / "scenario.db"
        db = Database(db_path)
        MigrationRunner(db).migrate()
        tel = TelemetryRepository(db)
        ver = ObservationVersionRepository(db)

        faults = spec.get("faults", {})
        stale_offset_min = int(faults.get("stale_minutes", 5))
        missing_xray_long = bool(faults.get("missing_xray_long", False))
        l1_switch = bool(faults.get("l1_source_switch", False))
        late_revision = bool(faults.get("late_dst_revision", False))
        donki_outage = bool(faults.get("donki_429_outage", False))

        # Populate realistic baseline archive
        xr_ts = at - timedelta(minutes=stale_offset_min)
        tel.save_xray([
            XRayData(
                timestamp=xr_ts,
                flux_short=2.5e-7,
                flux_long=MISSING if missing_xray_long else 1.5e-6,
                satellite="GOES-18",
                retrieved_at=at.isoformat(),
            )
        ])
        tel.save_protons([
            ProtonData(
                timestamp=xr_ts,
                flux_10mev=0.45,
                flux_50mev=0.1,
                flux_100mev=0.05,
                satellite="GOES-18",
                retrieved_at=at.isoformat(),
            )
        ])

        sw_rows: List[SolarWindData] = []
        for m in range(1, 30 * 60):
            ts = at - timedelta(minutes=m)
            sw_rows.append(
                SolarWindData(
                    timestamp=ts,
                    speed=440.0 if not l1_switch else 420.0,
                    density=5.2,
                    temperature=1e5,
                    bz=-2.5,
                    by=1.2,
                    bt=5.0,
                    source="DSCOVR",
                    active=not l1_switch,
                    retrieved_at=at.isoformat(),
                )
            )
        if l1_switch:
            for m in range(1, 45):
                ts = at - timedelta(minutes=m)
                sw_rows.append(
                    SolarWindData(
                        timestamp=ts,
                        speed=640.0,
                        density=9.5,
                        temperature=2e5,
                        bz=-12.0,
                        by=3.0,
                        bt=14.0,
                        source="ACE",
                        active=True,
                        retrieved_at=at.isoformat(),
                    )
                )
        tel.save_solar_wind(sw_rows)

        kp_rows = [
            KpObservation(
                timestamp=at - timedelta(hours=3 * k),
                kp=2.3,
                source="NOAA_SWPC",
                retrieved_at=(at - timedelta(hours=3 * k) + timedelta(minutes=10)).isoformat(),
                first_seen_at=(at - timedelta(hours=3 * k) + timedelta(minutes=10)).isoformat(),
            )
            for k in range(1, 10)
        ]
        tel.save_kp(kp_rows)
        ver.save_kp_versions(kp_rows)

        dst_rows = [
            DstObservation(
                timestamp=at - timedelta(hours=k),
                dst=-18.0 - 0.5 * k,
                source="KYOTO_SWPC",
                retrieved_at=(at - timedelta(hours=k) + timedelta(minutes=5)).isoformat(),
                first_seen_at=(at - timedelta(hours=k) + timedelta(minutes=5)).isoformat(),
            )
            for k in range(1, 32)
        ]
        tel.save_dst(dst_rows)
        ver.save_dst_versions(dst_rows)

        if late_revision:
            rev = DstObservation(
                timestamp=at - timedelta(hours=1),
                dst=-85.0,
                source="KYOTO_SWPC",
                retrieved_at=(at + timedelta(hours=2)).isoformat(),
                first_seen_at=(at + timedelta(hours=2)).isoformat(),
            )
            ver.save_dst_versions([rev])

        engine = ReplayEngine(config=cfg)
        as_known = engine.replay_at(db_path, at, policy=ReplayPolicy.AS_KNOWN_THEN)
        revised = (
            engine.replay_at(db_path, at, policy=ReplayPolicy.FINAL_REVISED_TRUTH)
            if late_revision
            else None
        )

        extra: Dict[str, Any] = {}
        if donki_outage:
            fake_donki = {
                "FLR": ProductResult("donki", "FLR", TransportStatus.RATE_LIMITED, ProductStatus.UNAVAILABLE, [], error="HTTP 429"),
                "CME": ProductResult("donki", "CME", TransportStatus.COOLDOWN_SKIPPED, ProductStatus.SKIPPED, [], error="skipped during DONKI HTTP 429 cooldown"),
                "GST": ProductResult("donki", "GST", TransportStatus.COOLDOWN_SKIPPED, ProductStatus.SKIPPED, [], error="skipped during DONKI HTTP 429 cooldown"),
            }
            dh = classify_donki_health(fake_donki)
            extra["donki_health"] = {
                "status": dh.status,
                "all_core_failed": dh.all_core_failed,
                "endpoint_status": dh.endpoint_status,
            }

        if revised is not None:
            comp = compare_assessments(
                as_known.assessment,
                as_known.assessment_hash,
                revised.assessment,
                revised.assessment_hash,
            )
            extra["revised_truth_comparison"] = comp.to_dict()
            extra["revised_dst"] = revised.assessment["measurements"]["dst"]["value"]

        return {
            "scenario": spec["scenario"],
            "replay": as_known.to_dict(),
            "extra": extra,
        }
