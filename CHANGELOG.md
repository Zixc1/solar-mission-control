# Changelog

## 6.2.0 — Forecast Value (2026-12-04)

### Frozen Evaluation, Shadow Mode & Release-Gate Evidence
- Froze deterministic 720-hour evaluation dataset (`datasets/v6_2_eval/eval_dataset_v6_2.json`, SHA-256 pinned in `manifest.json`) with explicit `train_calibration` (`0..359`), `purge_gap` (`6h`), `untouched_eval` (`366..719`), `as_known_then` vs. `final_revised_truth` revision policies, and `UNKNOWN_LEGACY` exclusion.
- Added non-intrusive prospective shadow evaluation (`nowcasting/shadow.py`, `NowcastingService.issue_with_shadow`) supporting candidate blends, single-member modes, and `DEGRADED_GAP` persistence fallbacks.
- Added 5-axis performance breakdowns (horizon, activity regime, input quality, source-switch, fallback mode), storm-episode detection/onset/peak/recovery scoring (`verification/event_scores.py`), and issued-interval Winkler scoring (`verification/conformal.py`).
- Enforced predeclared `PromotionGate` disposition (`apply_release_gate_disposition`, `ModelRegistry.retain_as_experimental`) retaining failing candidates as `EXPERIMENTAL`.
- Published v6.2 forecast-value evaluation report (`docs/forecast_value_v6_2.md`) and evidence-backed model cards under `model_registry/model_cards/`.

## 6.1.0 — Operational Reliability (2026-12-04)

### Operational Qualification & Recovery Hardening
- Added startup recovery in `SolarMissionControlApp` (`SnapshotStore.load_published_state()` + `cleanup_stale_staging()`) so restarts immediately restore `/ready`, `/api/snapshot`, and `/api/telemetry` from `published/current.json` and purge orphan staging directories.
- Made `MigrationRunner.migrate()` strictly transactional (`BEGIN IMMEDIATE` + statement-level execution + `COMMIT`/`ROLLBACK`) instead of implicit-commit `executescript()`.
- Enforced end-to-end `publication_id` consistency (`X-SMC-Publication-ID`, HTML `<meta name="smc-publication-id">` / `data-publication-id`, download form hidden field, release shortcut resolution, SSE state-change payloads, and GitHub Pages `data/dashboard.json`).
- Added process RSS memory, active worker count, SQLite WAL+SHM footprint, stage job duration percentiles (`p50`/`p95`/`max`), and per-route API latency metrics to `MetricsRegistry` and `/metrics`.
- Added automated operational reliability integration suite (`tests/integration/test_operational_reliability.py`) and executable qualification harness (`tools/run_v61_qualification.py`) producing `docs/operational_acceptance_v6_1.md`.

## 6.0.0 — Reproducible Operations (2026-11-25)

### Architecture & Provenance
- Modularized into `src/solar_mission_control/` with single-source-of-truth standalone distribution builder (`tools/build_standalone.py` -> `dist/solar_mission_control.py` + `dist/release_manifest.json`).
- Separated Transport (`FetchResult`), Product (`ProductResult`), Observation (`Measurement` with provenance, units, coordinate frame, quality flags, payload hash), and Assessment (`RiskAssessment`) layers.
- Preserved raw vs. cleaned measurements and persisted despike audit logs.
- Separated `smc-runtime/private/` operational state (databases, raw archive, runs, backups) from `smc-runtime/published/` browser-servable release bundles with atomic pointer swaps (`published/current.json`).
- Replaced scattered wall-clock reads with an injectable `Clock` (`utcnow()`, `fixed_clock`).

### Deterministic Replay & Outage Simulation
- Added offline deterministic replay (`smc replay --at <ISO>` and `smc replay --run-id <RUN_ID>`) supporting `as_known_then` and `final_revised_truth` (labeled `retrospective_analysis`) policies with content-hash verification and strict network blocking.
- Added built-in outage and anomaly scenario simulator (`smc simulate --scenario <name>`) with TOML scenario definitions under `scenarios/`.

### Persistence & Migrations
- Externalized SQLite schema migrations (`migrations/0001_baseline.sql` through `0005_publication_manifests.sql`) with checksum verification, online backup/restore, retention policies, and legacy v5.x database upgrade (`tools/convert_legacy_database.py`) preserving `UNKNOWN_LEGACY` without fabricating timestamps.

### Nowcasting & Verification Release Gates
- Added immutable forecast issuance records (`forecast_id`, `model_id`, `model_version`, `configuration_hash`, `input_snapshot_id`, `issued_at`, `target_start`, `target_end`, `target_semantics`).
- Implemented model lifecycle registry (`Experimental -> Shadow -> Candidate -> Operational`) and multi-criterion `PromotionGate` (chronological availability-aware evaluation, persistence baseline comparison, storm/quiet breakdowns, conformal coverage + interval width, untouched evaluation window).
- Kept ensemble spread explicitly labeled `member_disagreement_diagnostic_only`.

### Incident-Based Alerting
- Upgraded alerting to a persistent incident lifecycle (`OPEN -> UPDATED -> ACKNOWLEDGED -> RESOLVED`) with hysteresis, separate scientific vs. data-quality severity, distinct `assessment_unavailable` incident type, recovery notifications, per-channel delivery isolation & deduplication, and audited dead-letter replay.

### Service, Streaming, Observability & Dashboard
- Separated Standalone (loopback) and Service (ASGI/FastAPI when installed, with strict auth, request limits, security headers, and public/private artifact policy) profiles; GET endpoints are strictly read-only over published state.
- Added SSE event bus with `Last-Event-ID` replay buffer, live connection/timestamp UI indicators, interactive Provenance panels, honest `Unavailable`/`Stale`/`Insufficient evidence` states, and safe offline service-worker policy (never caching authenticated API routes).
- Added operational observability metrics (Prometheus exposition + structured JSON logs + optional OpenTelemetry tracing).

## 5.9.0-groundwork — Contracts & Provenance
- Added injectable clock, measurement provenance, despike audit table, migration 6 forecast provenance columns, and initial `replay --at` command in `solar_mission_control_v5_8.py`.

## 5.8.0 — Outage-Safe Risk & L1 Policy Hardening
- Resolved missing GOES channel coercion, DONKI outage classification and cache/cooldown ordering, nullable forecast & component scores, `ContextVar` fetch capture, immutable `PublishedState`, OS-level PSP subprocess timeouts, and optional SunPy Map/TimeSeries science context.
