"""Immutable forecast issuance and external forecast SQLite repository."""

from __future__ import annotations

import json
from typing import Any, Dict, Iterable, List, Optional

from solar_mission_control.domain.forecasts import ExternalForecastPoint, ForecastIssuance
from solar_mission_control.domain.telemetry import WriteResult
from solar_mission_control.storage.database import Database
from solar_mission_control.storage.transactions import transaction


class ForecastRepository:
    """Persists forecast issuances immutably before publication."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def save_issuance(self, issuance: ForecastIssuance) -> WriteResult:
        if not issuance.available or not issuance.predictions:
            return WriteResult(changed=0, attempted=0)
        changed = 0
        attempted = 0
        inputs_json = json.dumps(issuance.inputs, sort_keys=True)
        with transaction(self.db) as conn:
            for pred in issuance.predictions.values():
                attempted += 1
                cur = conn.execute(
                    """
                    INSERT OR IGNORE INTO ts_forecast_issuance (
                        forecast_id, horizon_hours, model_id, model_version, model_stage,
                        configuration_hash, input_snapshot_id, issued_at, target_start, target_end,
                        target_semantics, selected_l1_source, selection_reason,
                        dst_nt, kp_estimate, kp_target_semantics,
                        ensemble_mean_minus_std_nt, ensemble_mean_plus_std_nt, ensemble_spread_nt,
                        ensemble_spread_interpretation, conformal_lower_nt, conformal_upper_nt,
                        inputs_json, members_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        issuance.forecast_id,
                        pred.horizon_hours,
                        issuance.model_id,
                        issuance.model_version,
                        issuance.model_stage,
                        issuance.configuration_hash,
                        issuance.input_snapshot_id,
                        issuance.issued_at,
                        pred.target_start,
                        pred.target_end,
                        pred.target_semantics,
                        issuance.selected_l1_source,
                        issuance.selection_reason,
                        pred.dst_nt,
                        pred.kp_estimate,
                        pred.kp_target_semantics,
                        pred.ensemble_mean_minus_std_nt,
                        pred.ensemble_mean_plus_std_nt,
                        pred.ensemble_spread_nt,
                        pred.ensemble_spread_interpretation,
                        pred.conformal_lower_nt,
                        pred.conformal_upper_nt,
                        inputs_json,
                        json.dumps(pred.member_predictions_nt, sort_keys=True),
                    ),
                )
                if cur.rowcount and cur.rowcount > 0:
                    changed += 1
        return WriteResult(changed=changed, attempted=attempted)

    def save_external_forecasts(self, points: Iterable[ExternalForecastPoint]) -> WriteResult:
        items = list(points)
        if not items:
            return WriteResult(changed=0, attempted=0)
        changed = 0
        with transaction(self.db) as conn:
            for pt in items:
                cur = conn.execute(
                    """
                    INSERT OR IGNORE INTO ts_external_forecasts
                    (provider, product, issued_at, target_start, target_end, target_semantics, value, retrieved_at, payload_hash)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        pt.provider,
                        pt.product,
                        pt.issued_at,
                        pt.target_start,
                        pt.target_end,
                        pt.target_semantics,
                        pt.value,
                        pt.retrieved_at,
                        pt.payload_hash,
                    ),
                )
                if cur.rowcount and cur.rowcount > 0:
                    changed += 1
        return WriteResult(changed=changed, attempted=len(items))

    def list_issuances(
        self,
        *,
        model_version: Optional[str] = None,
        horizon_hours: Optional[int] = None,
        limit: int = 500,
    ) -> List[Dict[str, Any]]:
        clauses: List[str] = []
        params: List[Any] = []
        if model_version:
            clauses.append("model_version = ?")
            params.append(model_version)
        if horizon_hours is not None:
            clauses.append("horizon_hours = ?")
            params.append(int(horizon_hours))
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM ts_forecast_issuance {where} ORDER BY issued_at DESC LIMIT ?"
        params.append(int(limit))
        with self.db.connect(readonly=True) as conn:
            rows = conn.execute(sql, tuple(params)).fetchall()
        return [dict(r) for r in rows]

    def list_external_forecasts(self, product: str = "kp_3h_forecast", limit: int = 500) -> List[Dict[str, Any]]:
        with self.db.connect(readonly=True) as conn:
            rows = conn.execute(
                "SELECT * FROM ts_external_forecasts WHERE product = ? ORDER BY issued_at DESC LIMIT ?",
                (product, int(limit)),
            ).fetchall()
        return [dict(r) for r in rows]
