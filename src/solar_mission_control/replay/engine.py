"""Flagship offline deterministic replay engine supporting `--at` and `--run-id`."""

from __future__ import annotations

import os
import tempfile
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterator, Optional

import requests

from solar_mission_control.config.loader import build_app_config
from solar_mission_control.config.models import AppConfig
from solar_mission_control.core.clock import ensure_utc, fixed_clock, real_utcnow
from solar_mission_control.core.exceptions import NetworkDisabledError, ReplayError
from solar_mission_control.domain.enums import ReplayPolicy
from solar_mission_control.domain.snapshots import canonical_content_hash
from solar_mission_control.nowcasting.model_registry import ModelRegistry
from solar_mission_control.nowcasting.service import NowcastingService
from solar_mission_control.processing.despiking import despike_solar_wind
from solar_mission_control.processing.l1_consensus import compute_l1_consensus
from solar_mission_control.processing.l1_selection import select_nowcast_l1_source, select_observation_series
from solar_mission_control.processing.l1_validation import validate_l1_fleet
from solar_mission_control.processing.quality_assessment import assess_data_quality, build_measurements
from solar_mission_control.processing.timestamps import parse_utc_timestamp
from solar_mission_control.replay.input_selection import select_replay_inputs
from solar_mission_control.replay.manifest import ReplayExecutionMetadata, ReplayResult
from solar_mission_control.replay.truth_policy import resolve_truth_policy
from solar_mission_control.risk.engine import RiskEngine
from solar_mission_control.storage.backup import backup_database
from solar_mission_control.storage.database import Database
from solar_mission_control.storage.migration_runner import MigrationRunner
from solar_mission_control.storage.run_repository import RunRepository
from solar_mission_control.version import VERSION


@contextmanager
def _block_outbound_network() -> Iterator[None]:
    """Hard guard ensuring zero HTTP requests escape during deterministic replay."""
    orig_request = requests.Session.request

    def _forbid(*args: Any, **kwargs: Any) -> Any:
        raise NetworkDisabledError("Outbound network access is strictly forbidden during replay")

    requests.Session.request = _forbid  # type: ignore[assignment]
    try:
        yield
    finally:
        requests.Session.request = orig_request  # type: ignore[assignment]


class ReplayEngine:
    """Re-executes assessment and nowcasting from archived SQLite data with pinned clock & no network."""

    def __init__(self, config: Optional[AppConfig] = None, registry: Optional[ModelRegistry] = None) -> None:
        self.config = config or AppConfig()
        self.registry = registry or ModelRegistry()

    def replay_at(
        self,
        source_db_path: str | Path,
        at: datetime | str,
        *,
        policy: str | ReplayPolicy = ReplayPolicy.AS_KNOWN_THEN,
        hours_back: int = 48,
        allow_legacy: bool = False,
        config_override: Optional[AppConfig] = None,
        replay_run_id: Optional[str] = None,
    ) -> ReplayResult:
        """Re-run assessment at ``at`` on an isolated read-only copy of ``source_db_path``."""
        src = Path(source_db_path).resolve()
        if not src.is_file():
            raise ReplayError(f"Telemetry database not found: {src}")

        at_dt = parse_utc_timestamp(at) if isinstance(at, str) else ensure_utc(at)
        if at_dt is None:
            raise ReplayError(f"Invalid replay timestamp: {at!r}")

        policy_spec = resolve_truth_policy(policy)
        cfg = config_override or self.config

        with _block_outbound_network(), tempfile.TemporaryDirectory(prefix="smc_replay_") as tmp:
            copy_path = Path(tmp) / "replay_copy.db"
            backup_database(Database(src), copy_path)
            replay_db = Database(copy_path)
            MigrationRunner(replay_db).migrate()

            with fixed_clock(at_dt):
                selected = select_replay_inputs(
                    replay_db,
                    at=at_dt,
                    hours_back=hours_back,
                    policy=policy_spec.policy,
                    allow_legacy=allow_legacy,
                )
                cleaned_sw, despike_edits = (
                    despike_solar_wind(selected.solar_wind)
                    if cfg.l1_policy.despike_enabled
                    else (selected.solar_wind, [])
                )
                l1_val = validate_l1_fleet(
                    cleaned_sw,
                    window_minutes=30,
                    max_staleness_seconds=cfg.l1_policy.max_staleness_seconds,
                    reference_time=at_dt,
                )
                obs_sw, obs_sel = select_observation_series(
                    cleaned_sw,
                    l1_val,
                    policy=cfg.l1_policy.observation_policy,
                    max_staleness_seconds=cfg.risk.max_solar_wind_age_seconds,
                    reference_time=at_dt,
                )
                nowcast_sel = select_nowcast_l1_source(l1_val)
                l1_cons = compute_l1_consensus(l1_val)

                measurements = build_measurements(
                    xray=selected.xray,
                    protons=selected.protons,
                    solar_wind=obs_sw,
                    kp=selected.kp,
                    dst=selected.dst,
                    risk_cfg=cfg.risk,
                    despike_edits=despike_edits,
                    reference_time=at_dt,
                )
                quality = assess_data_quality(
                    measurements,
                    cfg.risk.required_components,
                    donki_status="UNAVAILABLE",
                    despike_edits_count=len(despike_edits),
                )
                risk, outlook = RiskEngine(cfg.risk).assess(
                    measurements,
                    l1_source_policy={
                        "observation_policy": cfg.l1_policy.observation_policy,
                        "observation_source": obs_sel.selected_source,
                        "observation_selection_reason": obs_sel.selection_reason,
                        "nowcast_policy": cfg.l1_policy.nowcast_policy,
                        "nowcast_source": nowcast_sel.selected_source,
                        "nowcast_selection_reason": nowcast_sel.selection_reason,
                    },
                )
                nowcast = NowcastingService(cfg, forecast_repo=None, registry=self.registry).issue(
                    solar_wind=cleaned_sw,
                    dst=selected.dst,
                    kp=selected.kp,
                    l1_selection=nowcast_sel,
                    l1_consensus=l1_cons,
                    reference_time=at_dt,
                    archive=False,
                )

                assessment: Dict[str, Any] = {
                    "policy": policy_spec.policy.value,
                    "retrospective_analysis": policy_spec.retrospective_analysis,
                    "simulated_at": at_dt.isoformat(),
                    "configuration_hash": cfg.configuration_hash(),
                    "measurements": {k: m.to_dict() for k, m in sorted(measurements.items())},
                    "data_quality": quality.to_dict(),
                    "risk": risk.to_dict(),
                    "forecast_outlook": outlook.to_dict(),
                    "nowcast": nowcast.to_dict(),
                    "l1_validation": l1_val.to_dict(),
                    "despike_edits": [e.to_dict() for e in despike_edits],
                    "input_provenance": selected.input_provenance,
                }

        assessment_hash = canonical_content_hash(assessment)
        return ReplayResult(
            policy=policy_spec.policy.value,
            retrospective_analysis=policy_spec.retrospective_analysis,
            simulated_at=at_dt.isoformat(),
            configuration_hash=cfg.configuration_hash(),
            assessment_hash=assessment_hash,
            assessment=assessment,
            limitations=selected.limitations,
            execution=ReplayExecutionMetadata(
                version=VERSION,
                source_db=str(src),
                executed_at=real_utcnow().isoformat(),
                network_access=False,
                replay_run_id=replay_run_id,
            ),
        )

    def replay_run_id(
        self,
        source_db_path: str | Path,
        run_id: str,
        *,
        policy: str | ReplayPolicy = ReplayPolicy.AS_KNOWN_THEN,
        allow_legacy: bool = False,
    ) -> ReplayResult:
        """Look up a recorded ``RUN_ID`` in ``operational_runs`` and replay it deterministically."""
        src = Path(source_db_path).resolve()
        if not src.is_file():
            raise ReplayError(f"Database not found: {src}")
        run_rec = RunRepository(Database(src)).get_run(run_id)
        if run_rec is None:
            raise ReplayError(f"Operational run not found: {run_id}")
        at_str = run_rec.get("started_at")
        if not at_str:
            raise ReplayError(f"Run {run_id} missing started_at timestamp")
        cfg_override = None
        if isinstance(run_rec.get("configuration_redacted"), dict) and run_rec["configuration_redacted"]:
            try:
                cfg_override = build_app_config(run_rec["configuration_redacted"])
            except Exception:
                cfg_override = None
        return self.replay_at(
            src,
            at_str,
            policy=policy,
            allow_legacy=allow_legacy,
            config_override=cfg_override,
            replay_run_id=run_id,
        )
