"""Immutable observation version store (Kp, Dst revisions, and despike audit trail)."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Dict, Iterable, List, Optional

from solar_mission_control.core.clock import ensure_utc, utcnow_iso
from solar_mission_control.domain.provenance import DespikeEdit
from solar_mission_control.domain.telemetry import DstObservation, KpObservation, WriteResult
from solar_mission_control.processing.finite_numbers import is_finite_number
from solar_mission_control.processing.timestamps import parse_utc_timestamp
from solar_mission_control.storage.database import Database
from solar_mission_control.storage.transactions import transaction


class ObservationVersionRepository:
    """Stores immutable observation versions supporting as-known-then vs revised-truth queries."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def save_kp_versions(
        self,
        records: Iterable[KpObservation],
        retrieved_at: Optional[datetime] = None,
    ) -> WriteResult:
        items = list(records)
        if not items:
            return WriteResult(changed=0, attempted=0)
        ret_iso = ensure_utc(retrieved_at).isoformat() if retrieved_at else utcnow_iso()
        changed = 0
        with transaction(self.db) as conn:
            for item in items:
                if not is_finite_number(item.kp):
                    continue
                obs_dt = ensure_utc(item.timestamp)
                t_start = obs_dt.isoformat()
                t_end = (obs_dt + timedelta(hours=3)).isoformat()
                first_seen = item.first_seen_at or item.retrieved_at or ret_iso
                cur = conn.execute(
                    """
                    INSERT OR IGNORE INTO ts_observation_versions
                    (product, source, observed_at, target_start, target_end, value,
                     observation_class, provider_issued_at, retrieved_at, first_seen_at,
                     availability_status, payload_hash)
                    VALUES ('kp_3h', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item.source,
                        t_start,
                        t_start,
                        t_end,
                        float(item.kp),
                        item.observation_class,
                        item.provider_issued_at,
                        item.retrieved_at or ret_iso,
                        first_seen if item.availability_status == "KNOWN" else None,
                        item.availability_status,
                        item.payload_hash,
                    ),
                )
                if cur.rowcount and cur.rowcount > 0:
                    changed += 1
        return WriteResult(changed=changed, attempted=len(items))

    def save_dst_versions(
        self,
        records: Iterable[DstObservation],
        retrieved_at: Optional[datetime] = None,
    ) -> WriteResult:
        items = list(records)
        if not items:
            return WriteResult(changed=0, attempted=0)
        ret_iso = ensure_utc(retrieved_at).isoformat() if retrieved_at else utcnow_iso()
        changed = 0
        with transaction(self.db) as conn:
            for item in items:
                if not is_finite_number(item.dst):
                    continue
                obs_iso = ensure_utc(item.timestamp).isoformat()
                first_seen = item.first_seen_at or item.retrieved_at or ret_iso
                cur = conn.execute(
                    """
                    INSERT OR IGNORE INTO ts_dst_versions
                    (observed_at, dst, source, provider_issued_at, retrieved_at, first_seen_at,
                     availability_status, payload_hash)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        obs_iso,
                        float(item.dst),
                        item.source,
                        item.provider_issued_at,
                        item.retrieved_at or ret_iso,
                        first_seen if item.availability_status == "KNOWN" else None,
                        item.availability_status,
                        item.payload_hash,
                    ),
                )
                if cur.rowcount and cur.rowcount > 0:
                    changed += 1
        return WriteResult(changed=changed, attempted=len(items))

    def save_despike_edits(self, edits: Iterable[DespikeEdit], recorded_at: Optional[datetime] = None) -> WriteResult:
        items = list(edits)
        if not items:
            return WriteResult(changed=0, attempted=0)
        rec_iso = ensure_utc(recorded_at).isoformat() if recorded_at else utcnow_iso()
        changed = 0
        with transaction(self.db) as conn:
            for edit in items:
                cur = conn.execute(
                    """
                    INSERT OR IGNORE INTO ts_despike_log
                    (source, observation_time, field_name, raw_value, cleaned_value, method, recorded_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        edit.source,
                        edit.observation_time,
                        edit.field_name,
                        edit.raw_value,
                        edit.cleaned_value,
                        edit.method,
                        rec_iso,
                    ),
                )
                if cur.rowcount and cur.rowcount > 0:
                    changed += 1
        return WriteResult(changed=changed, attempted=len(items))

    def get_kp_as_known_at(
        self,
        start: datetime,
        end: datetime,
        as_of: datetime,
        allow_legacy: bool = False,
    ) -> List[KpObservation]:
        """Return latest Kp version for each target_start known on or before ``as_of``."""
        s_iso = ensure_utc(start).isoformat()
        e_iso = ensure_utc(end).isoformat()
        as_of_iso = ensure_utc(as_of).isoformat()
        with self.db.connect(readonly=True) as conn:
            if allow_legacy:
                rows = conn.execute(
                    """
                    SELECT * FROM ts_observation_versions
                    WHERE product='kp_3h' AND target_start >= ? AND target_start <= ?
                      AND ((availability_status='KNOWN' AND first_seen_at <= ?)
                           OR availability_status='UNKNOWN_LEGACY')
                    ORDER BY target_start, COALESCE(first_seen_at, ''), version_id
                    """,
                    (s_iso, e_iso, as_of_iso),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT * FROM ts_observation_versions
                    WHERE product='kp_3h' AND target_start >= ? AND target_start <= ?
                      AND availability_status='KNOWN' AND first_seen_at <= ?
                    ORDER BY target_start, first_seen_at, version_id
                    """,
                    (s_iso, e_iso, as_of_iso),
                ).fetchall()
        latest_by_ts: Dict[str, KpObservation] = {}
        for r in rows:
            ts = parse_utc_timestamp(r["target_start"])
            if ts is None:
                continue
            latest_by_ts[r["target_start"]] = KpObservation(
                timestamp=ts,
                kp=float(r["value"]),
                observation_class=r["observation_class"],
                source=r["source"],
                retrieved_at=r["retrieved_at"],
                first_seen_at=r["first_seen_at"],
                provider_issued_at=r["provider_issued_at"],
                availability_status=r["availability_status"],
                payload_hash=r["payload_hash"],
            )
        return [latest_by_ts[k] for k in sorted(latest_by_ts)]

    def get_dst_as_known_at(
        self,
        start: datetime,
        end: datetime,
        as_of: datetime,
        allow_legacy: bool = False,
    ) -> List[DstObservation]:
        """Return latest Dst revision for each observed_at known on or before ``as_of``."""
        s_iso = ensure_utc(start).isoformat()
        e_iso = ensure_utc(end).isoformat()
        as_of_iso = ensure_utc(as_of).isoformat()
        with self.db.connect(readonly=True) as conn:
            if allow_legacy:
                rows = conn.execute(
                    """
                    SELECT * FROM ts_dst_versions
                    WHERE observed_at >= ? AND observed_at <= ?
                      AND ((availability_status='KNOWN' AND first_seen_at <= ?)
                           OR availability_status='UNKNOWN_LEGACY')
                    ORDER BY observed_at, COALESCE(first_seen_at, ''), revision_id
                    """,
                    (s_iso, e_iso, as_of_iso),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT * FROM ts_dst_versions
                    WHERE observed_at >= ? AND observed_at <= ?
                      AND availability_status='KNOWN' AND first_seen_at <= ?
                    ORDER BY observed_at, first_seen_at, revision_id
                    """,
                    (s_iso, e_iso, as_of_iso),
                ).fetchall()
        latest_by_ts: Dict[str, DstObservation] = {}
        for r in rows:
            ts = parse_utc_timestamp(r["observed_at"])
            if ts is None:
                continue
            latest_by_ts[r["observed_at"]] = DstObservation(
                timestamp=ts,
                dst=float(r["dst"]),
                source=r["source"],
                retrieved_at=r["retrieved_at"],
                first_seen_at=r["first_seen_at"],
                provider_issued_at=r["provider_issued_at"],
                availability_status=r["availability_status"],
                payload_hash=r["payload_hash"],
            )
        return [latest_by_ts[k] for k in sorted(latest_by_ts)]

    def get_latest_revised_dst(self, start: datetime, end: datetime) -> List[DstObservation]:
        """Return the final revised Dst value for each observed_at (for retrospective analysis)."""
        s_iso = ensure_utc(start).isoformat()
        e_iso = ensure_utc(end).isoformat()
        with self.db.connect(readonly=True) as conn:
            rows = conn.execute(
                """
                SELECT * FROM ts_dst_versions
                WHERE observed_at >= ? AND observed_at <= ?
                ORDER BY observed_at, COALESCE(first_seen_at, ''), revision_id
                """,
                (s_iso, e_iso),
            ).fetchall()
        latest_by_ts: Dict[str, DstObservation] = {}
        for r in rows:
            ts = parse_utc_timestamp(r["observed_at"])
            if ts is None:
                continue
            latest_by_ts[r["observed_at"]] = DstObservation(
                timestamp=ts,
                dst=float(r["dst"]),
                source=r["source"],
                retrieved_at=r["retrieved_at"],
                first_seen_at=r["first_seen_at"],
                provider_issued_at=r["provider_issued_at"],
                availability_status=r["availability_status"],
                payload_hash=r["payload_hash"],
            )
        return [latest_by_ts[k] for k in sorted(latest_by_ts)]

    def get_latest_revised_kp(self, start: datetime, end: datetime) -> List[KpObservation]:
        """Return the final revised Kp value for each target_start (for retrospective analysis)."""
        s_iso = ensure_utc(start).isoformat()
        e_iso = ensure_utc(end).isoformat()
        with self.db.connect(readonly=True) as conn:
            rows = conn.execute(
                """
                SELECT * FROM ts_observation_versions
                WHERE product='kp_3h' AND target_start >= ? AND target_start <= ?
                ORDER BY target_start, COALESCE(first_seen_at, ''), version_id
                """,
                (s_iso, e_iso),
            ).fetchall()
        latest_by_ts: Dict[str, KpObservation] = {}
        for r in rows:
            ts = parse_utc_timestamp(r["target_start"])
            if ts is None:
                continue
            latest_by_ts[r["target_start"]] = KpObservation(
                timestamp=ts,
                kp=float(r["value"]),
                observation_class=r["observation_class"],
                source=r["source"],
                retrieved_at=r["retrieved_at"],
                first_seen_at=r["first_seen_at"],
                provider_issued_at=r["provider_issued_at"],
                availability_status=r["availability_status"],
                payload_hash=r["payload_hash"],
            )
        return [latest_by_ts[k] for k in sorted(latest_by_ts)]
