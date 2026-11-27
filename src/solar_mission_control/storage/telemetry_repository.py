"""Telemetry time-series SQLite repository preserving SQL NULL <-> float('nan') for missing channels."""

from __future__ import annotations

from datetime import datetime
from typing import Iterable, List, Optional

from solar_mission_control.core.clock import ensure_utc
from solar_mission_control.domain.telemetry import (
    DstObservation,
    KpObservation,
    ProtonData,
    SolarWindData,
    WriteResult,
    XRayData,
)
from solar_mission_control.processing.finite_numbers import MISSING, is_finite_number
from solar_mission_control.processing.timestamps import parse_utc_timestamp
from solar_mission_control.storage.database import Database
from solar_mission_control.storage.transactions import transaction


def _sql_float(val: float) -> Optional[float]:
    return float(val) if is_finite_number(val) else None


def _read_float(val: object) -> float:
    return float(val) if is_finite_number(val) else MISSING


class TelemetryRepository:
    """Reads and writes normalized telemetry series with strict NaN/NULL preservation."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def save_xray(self, records: Iterable[XRayData]) -> WriteResult:
        items = list(records)
        if not items:
            return WriteResult(changed=0, attempted=0)
        changed = 0
        with transaction(self.db) as conn:
            for item in items:
                cur = conn.execute(
                    """
                    INSERT OR REPLACE INTO ts_xray
                    (timestamp, satellite, flux_short, flux_long, retrieved_at, provider_issued_at, payload_hash)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        ensure_utc(item.timestamp).isoformat(),
                        item.satellite,
                        _sql_float(item.flux_short),
                        _sql_float(item.flux_long),
                        item.retrieved_at,
                        item.provider_issued_at,
                        item.payload_hash,
                    ),
                )
                changed += cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
        return WriteResult(changed=changed, attempted=len(items))

    def get_xray_range(self, start: datetime, end: datetime) -> List[XRayData]:
        s_iso = ensure_utc(start).isoformat()
        e_iso = ensure_utc(end).isoformat()
        with self.db.connect(readonly=True) as conn:
            rows = conn.execute(
                "SELECT * FROM ts_xray WHERE timestamp >= ? AND timestamp <= ? ORDER BY timestamp",
                (s_iso, e_iso),
            ).fetchall()
        out: List[XRayData] = []
        for r in rows:
            ts = parse_utc_timestamp(r["timestamp"])
            if ts is None:
                continue
            out.append(
                XRayData(
                    timestamp=ts,
                    flux_short=_read_float(r["flux_short"]),
                    flux_long=_read_float(r["flux_long"]),
                    satellite=r["satellite"],
                    retrieved_at=r["retrieved_at"],
                    provider_issued_at=r["provider_issued_at"],
                    payload_hash=r["payload_hash"],
                )
            )
        return out

    def save_protons(self, records: Iterable[ProtonData]) -> WriteResult:
        items = list(records)
        if not items:
            return WriteResult(changed=0, attempted=0)
        changed = 0
        with transaction(self.db) as conn:
            for item in items:
                cur = conn.execute(
                    """
                    INSERT OR REPLACE INTO ts_protons
                    (timestamp, satellite, flux_10mev, flux_50mev, flux_100mev, retrieved_at, provider_issued_at, payload_hash)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        ensure_utc(item.timestamp).isoformat(),
                        item.satellite,
                        _sql_float(item.flux_10mev),
                        _sql_float(item.flux_50mev),
                        _sql_float(item.flux_100mev),
                        item.retrieved_at,
                        item.provider_issued_at,
                        item.payload_hash,
                    ),
                )
                changed += cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
        return WriteResult(changed=changed, attempted=len(items))

    def get_protons_range(self, start: datetime, end: datetime) -> List[ProtonData]:
        s_iso = ensure_utc(start).isoformat()
        e_iso = ensure_utc(end).isoformat()
        with self.db.connect(readonly=True) as conn:
            rows = conn.execute(
                "SELECT * FROM ts_protons WHERE timestamp >= ? AND timestamp <= ? ORDER BY timestamp",
                (s_iso, e_iso),
            ).fetchall()
        out: List[ProtonData] = []
        for r in rows:
            ts = parse_utc_timestamp(r["timestamp"])
            if ts is None:
                continue
            out.append(
                ProtonData(
                    timestamp=ts,
                    flux_10mev=_read_float(r["flux_10mev"]),
                    flux_50mev=_read_float(r["flux_50mev"]),
                    flux_100mev=_read_float(r["flux_100mev"]),
                    satellite=r["satellite"],
                    retrieved_at=r["retrieved_at"],
                    provider_issued_at=r["provider_issued_at"],
                    payload_hash=r["payload_hash"],
                )
            )
        return out

    def save_solar_wind(self, records: Iterable[SolarWindData]) -> WriteResult:
        items = list(records)
        if not items:
            return WriteResult(changed=0, attempted=0)
        changed = 0
        with transaction(self.db) as conn:
            for item in items:
                cur = conn.execute(
                    """
                    INSERT OR REPLACE INTO ts_solar_wind
                    (timestamp, source, speed, density, temperature, bz, by, bt, active, retrieved_at, provider_issued_at, payload_hash)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        ensure_utc(item.timestamp).isoformat(),
                        item.source,
                        _sql_float(item.speed),
                        _sql_float(item.density),
                        _sql_float(item.temperature),
                        _sql_float(item.bz),
                        _sql_float(item.by),
                        _sql_float(item.bt),
                        1 if item.active else 0,
                        item.retrieved_at,
                        item.provider_issued_at,
                        item.payload_hash,
                    ),
                )
                changed += cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
        return WriteResult(changed=changed, attempted=len(items))

    def get_solar_wind_range(
        self,
        start: datetime,
        end: datetime,
        *,
        source: Optional[str] = None,
        active_only: bool = False,
    ) -> List[SolarWindData]:
        s_iso = ensure_utc(start).isoformat()
        e_iso = ensure_utc(end).isoformat()
        clauses = ["timestamp >= ?", "timestamp <= ?"]
        params: List[object] = [s_iso, e_iso]
        if source:
            clauses.append("source = ?")
            params.append(source)
        if active_only:
            clauses.append("active = 1")
        sql = f"SELECT * FROM ts_solar_wind WHERE {' AND '.join(clauses)} ORDER BY timestamp"
        with self.db.connect(readonly=True) as conn:
            rows = conn.execute(sql, tuple(params)).fetchall()
        out: List[SolarWindData] = []
        for r in rows:
            ts = parse_utc_timestamp(r["timestamp"])
            if ts is None:
                continue
            out.append(
                SolarWindData(
                    timestamp=ts,
                    speed=_read_float(r["speed"]),
                    density=_read_float(r["density"]),
                    temperature=_read_float(r["temperature"]),
                    bz=_read_float(r["bz"]),
                    by=_read_float(r["by"]),
                    bt=_read_float(r["bt"]),
                    source=r["source"],
                    active=bool(r["active"]),
                    retrieved_at=r["retrieved_at"],
                    provider_issued_at=r["provider_issued_at"],
                    payload_hash=r["payload_hash"],
                )
            )
        return out

    def save_kp(self, records: Iterable[KpObservation]) -> WriteResult:
        items = list(records)
        if not items:
            return WriteResult(changed=0, attempted=0)
        changed = 0
        with transaction(self.db) as conn:
            for item in items:
                if not is_finite_number(item.kp):
                    continue
                cur = conn.execute(
                    """
                    INSERT OR REPLACE INTO ts_kp
                    (timestamp, kp, observation_class, source, retrieved_at, provider_issued_at, payload_hash)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        ensure_utc(item.timestamp).isoformat(),
                        float(item.kp),
                        item.observation_class,
                        item.source,
                        item.retrieved_at,
                        item.provider_issued_at,
                        item.payload_hash,
                    ),
                )
                changed += cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
        return WriteResult(changed=changed, attempted=len(items))

    def get_kp_range(self, start: datetime, end: datetime) -> List[KpObservation]:
        s_iso = ensure_utc(start).isoformat()
        e_iso = ensure_utc(end).isoformat()
        with self.db.connect(readonly=True) as conn:
            rows = conn.execute(
                "SELECT * FROM ts_kp WHERE timestamp >= ? AND timestamp <= ? ORDER BY timestamp",
                (s_iso, e_iso),
            ).fetchall()
        out: List[KpObservation] = []
        for r in rows:
            ts = parse_utc_timestamp(r["timestamp"])
            if ts is None:
                continue
            out.append(
                KpObservation(
                    timestamp=ts,
                    kp=float(r["kp"]),
                    observation_class=r["observation_class"],
                    source=r["source"],
                    retrieved_at=r["retrieved_at"],
                    provider_issued_at=r["provider_issued_at"],
                    payload_hash=r["payload_hash"],
                )
            )
        return out

    def save_dst(self, records: Iterable[DstObservation]) -> WriteResult:
        items = list(records)
        if not items:
            return WriteResult(changed=0, attempted=0)
        changed = 0
        with transaction(self.db) as conn:
            for item in items:
                if not is_finite_number(item.dst):
                    continue
                cur = conn.execute(
                    """
                    INSERT OR REPLACE INTO ts_dst
                    (timestamp, dst, source, retrieved_at, provider_issued_at, payload_hash)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        ensure_utc(item.timestamp).isoformat(),
                        float(item.dst),
                        item.source,
                        item.retrieved_at,
                        item.provider_issued_at,
                        item.payload_hash,
                    ),
                )
                changed += cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
        return WriteResult(changed=changed, attempted=len(items))

    def get_dst_range(self, start: datetime, end: datetime) -> List[DstObservation]:
        s_iso = ensure_utc(start).isoformat()
        e_iso = ensure_utc(end).isoformat()
        with self.db.connect(readonly=True) as conn:
            rows = conn.execute(
                "SELECT * FROM ts_dst WHERE timestamp >= ? AND timestamp <= ? ORDER BY timestamp",
                (s_iso, e_iso),
            ).fetchall()
        out: List[DstObservation] = []
        for r in rows:
            ts = parse_utc_timestamp(r["timestamp"])
            if ts is None:
                continue
            out.append(
                DstObservation(
                    timestamp=ts,
                    dst=float(r["dst"]),
                    source=r["source"],
                    retrieved_at=r["retrieved_at"],
                    provider_issued_at=r["provider_issued_at"],
                    payload_hash=r["payload_hash"],
                )
            )
        return out
