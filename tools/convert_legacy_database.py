"""Migrates a legacy v5.x solar_telemetry.db into v6.0 without fabricating provenance timestamps."""

from __future__ import annotations

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Dict

from solar_mission_control.core.clock import utcnow_iso
from solar_mission_control.processing.timestamps import parse_utc_timestamp
from solar_mission_control.storage.database import Database
from solar_mission_control.storage.migration_runner import MigrationRunner
from solar_mission_control.storage.transactions import transaction


def convert_legacy_database(src_path: str | Path, dest_path: str | Path) -> Dict[str, int]:
    """Copy v5.x telemetry tables into a v6.0 DB preserving KNOWN & UNKNOWN_LEGACY provenance."""
    src = Path(src_path).resolve()
    if not src.is_file():
        raise FileNotFoundError(f"Legacy database not found: {src}")

    dest_db = Database(dest_path)
    MigrationRunner(dest_db).migrate()
    counts: Dict[str, int] = {
        "xray": 0,
        "protons": 0,
        "solar_wind": 0,
        "kp": 0,
        "dst": 0,
        "kp_versions": 0,
        "dst_versions": 0,
        "kp_legacy": 0,
        "dst_legacy": 0,
    }

    with closing(sqlite3.connect(f"file:{src.as_posix()}?mode=ro", uri=True)) as sconn:
        sconn.row_factory = sqlite3.Row
        tables = {
            r[0]
            for r in sconn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }

        with transaction(dest_db) as dconn:
            if "ts_xray" in tables:
                for raw_r in sconn.execute("SELECT * FROM ts_xray"):
                    r = dict(raw_r)
                    ts = parse_utc_timestamp(r.get("timestamp"))
                    if ts is None:
                        continue
                    sat = str(r.get("satellite") or r.get("source") or "GOES")
                    dconn.execute(
                        "INSERT OR IGNORE INTO ts_xray (timestamp, satellite, flux_short, flux_long) VALUES (?, ?, ?, ?)",
                        (ts.isoformat(), sat, r.get("flux_short"), r.get("flux_long")),
                    )
                    counts["xray"] += 1

            if "ts_protons" in tables:
                for raw_r in sconn.execute("SELECT * FROM ts_protons"):
                    r = dict(raw_r)
                    ts = parse_utc_timestamp(r.get("timestamp"))
                    if ts is None:
                        continue
                    sat = str(r.get("satellite") or r.get("source") or "GOES")
                    dconn.execute(
                        "INSERT OR IGNORE INTO ts_protons (timestamp, satellite, flux_10mev, flux_50mev, flux_100mev) VALUES (?, ?, ?, ?, ?)",
                        (ts.isoformat(), sat, r.get("flux_10mev"), r.get("flux_50mev"), r.get("flux_100mev")),
                    )
                    counts["protons"] += 1

            if "ts_solar_wind" in tables:
                for raw_r in sconn.execute("SELECT * FROM ts_solar_wind"):
                    r = dict(raw_r)
                    ts = parse_utc_timestamp(r.get("timestamp"))
                    if ts is None:
                        continue
                    dconn.execute(
                        """
                        INSERT OR IGNORE INTO ts_solar_wind
                        (timestamp, source, speed, density, temperature, bz, by, bt, active)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            ts.isoformat(),
                            str(r.get("source") or "UNKNOWN"),
                            r.get("speed"),
                            r.get("density"),
                            r.get("temperature"),
                            r.get("bz"),
                            r.get("by"),
                            r.get("bt"),
                            int(r.get("active") or 0),
                        ),
                    )
                    counts["solar_wind"] += 1

            seen_kp_targets = set()
            if "ts_observation_versions" in tables:
                for raw_r in sconn.execute("SELECT * FROM ts_observation_versions"):
                    r = dict(raw_r)
                    ts = parse_utc_timestamp(r.get("target_start") or r.get("observed_at"))
                    val = r.get("value")
                    if ts is None or val is None:
                        continue
                    t_iso = ts.isoformat()
                    seen_kp_targets.add(t_iso)
                    dconn.execute(
                        """
                        INSERT OR IGNORE INTO ts_observation_versions
                        (product, source, observed_at, target_start, target_end, value, observation_class,
                         provider_issued_at, retrieved_at, first_seen_at, availability_status, payload_hash)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            str(r.get("product") or "kp_3h"),
                            str(r.get("source") or "NOAA_SWPC"),
                            t_iso,
                            t_iso,
                            r.get("target_end"),
                            float(val),
                            str(r.get("observation_class") or "observed"),
                            r.get("provider_issued_at"),
                            r.get("retrieved_at"),
                            r.get("first_seen_at"),
                            str(r.get("availability_status") or "UNKNOWN_LEGACY"),
                            r.get("payload_hash"),
                        ),
                    )
                    counts["kp_versions"] += 1

            if "ts_kp" in tables:
                for raw_r in sconn.execute("SELECT * FROM ts_kp"):
                    r = dict(raw_r)
                    ts = parse_utc_timestamp(r.get("timestamp"))
                    kp_v = r.get("kp")
                    if ts is None or kp_v is None:
                        continue
                    t_iso = ts.isoformat()
                    dconn.execute(
                        "INSERT OR IGNORE INTO ts_kp (timestamp, kp, observation_class) VALUES (?, ?, ?)",
                        (t_iso, float(kp_v), str(r.get("observed") or "observed")),
                    )
                    counts["kp"] += 1
                    if t_iso not in seen_kp_targets:
                        dconn.execute(
                            """
                            INSERT OR IGNORE INTO ts_observation_versions
                            (product, source, observed_at, target_start, value, observation_class,
                             provider_issued_at, retrieved_at, first_seen_at, availability_status)
                            VALUES ('kp_3h', 'LEGACY_V5', ?, ?, ?, 'observed', NULL, NULL, NULL, 'UNKNOWN_LEGACY')
                            """,
                            (t_iso, t_iso, float(kp_v)),
                        )
                        counts["kp_legacy"] += 1

            seen_dst_ts = set()
            if "ts_dst_versions" in tables:
                for raw_r in sconn.execute("SELECT * FROM ts_dst_versions"):
                    r = dict(raw_r)
                    ts = parse_utc_timestamp(r.get("observed_at") or r.get("timestamp"))
                    val = r.get("dst")
                    if ts is None or val is None:
                        continue
                    t_iso = ts.isoformat()
                    seen_dst_ts.add(t_iso)
                    dconn.execute(
                        """
                        INSERT OR IGNORE INTO ts_dst_versions
                        (observed_at, dst, source, provider_issued_at, retrieved_at, first_seen_at, availability_status, payload_hash)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            t_iso,
                            float(val),
                            str(r.get("source") or "KYOTO_SWPC"),
                            r.get("provider_issued_at"),
                            r.get("retrieved_at"),
                            r.get("first_seen_at"),
                            str(r.get("availability_status") or "UNKNOWN_LEGACY"),
                            r.get("payload_hash"),
                        ),
                    )
                    counts["dst_versions"] += 1

            if "ts_dst" in tables:
                for raw_r in sconn.execute("SELECT * FROM ts_dst"):
                    r = dict(raw_r)
                    ts = parse_utc_timestamp(r.get("timestamp"))
                    dst_v = r.get("dst")
                    if ts is None or dst_v is None:
                        continue
                    t_iso = ts.isoformat()
                    dconn.execute(
                        "INSERT OR IGNORE INTO ts_dst (timestamp, dst) VALUES (?, ?)",
                        (t_iso, float(dst_v)),
                    )
                    counts["dst"] += 1
                    if t_iso not in seen_dst_ts:
                        dconn.execute(
                            """
                            INSERT OR IGNORE INTO ts_dst_versions
                            (observed_at, dst, source, provider_issued_at, retrieved_at, first_seen_at, availability_status)
                            VALUES (?, ?, 'LEGACY_V5', NULL, NULL, NULL, 'UNKNOWN_LEGACY')
                            """,
                            (t_iso, float(dst_v)),
                        )
                        counts["dst_legacy"] += 1

    return counts


def main() -> int:
    parser = argparse.ArgumentParser(description="Convert a v5.x telemetry DB to Solar Mission Control 6.0")
    parser.add_argument("--src", required=True, help="Path to legacy solar_telemetry.db")
    parser.add_argument("--dest", required=True, help="Output v6.0 SQLite database path")
    args = parser.parse_args()
    summary = convert_legacy_database(args.src, args.dest)
    print(json.dumps({"converted_at": utcnow_iso(), "counts": summary}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
