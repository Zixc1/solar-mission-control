# Solar Mission Control 6.1.0 (Operational Reliability) — Operational Acceptance Report

- **Generated (UTC):** `2026-12-04T15:21:24.799567+00:00`
- **Platform:** `Windows-11-10.0.26300-SP0` | **Python:** `3.12.10`
- **Standalone Bundle SHA-256:** `bd030306be748910...`
- **Overall Qualification Verdict:** **PASS**

---

## Executive Qualification Scorecard

| Deliverable | Gate | Status | Key Measured Evidence |
|---|---|---|---|
| 1. Soak-Test Campaign | 16 cycles (acquisition, publication, alerts, plots/HTML/PDF) | **PASS** | 16 cycles, 3 webhooks, 20 SSE events, 0 HTTP errors |
| 2. Resource Budgets | Memory, threads, DB growth, job p95, API p95 | **PASS** | Peak RSS 438.69 MB, Thread delta 1, DB 60.0 KB/cycle, API p95 20.365 ms |
| 3. Recovery Exercises | Real OS `proc.kill()` during acquisition, migration, publication | **PASS** | 3/3 exercises passed |
| 4. Backup / Restore Qualification | Clean-environment restore & deterministic run replay | **PASS** | 3/3 archived runs reproduced bit-for-bit (`network_access=False`) |
| 5. Distribution Parity | Modular `src/` package vs. standalone `dist/solar_mission_control.py` | **PASS** | 7/7 scenarios + 4/4 render hashes identical |
| 6. Publication Consistency | API, dashboard, downloads, SSE, Pages export | **PASS** | 3/3 sequential releases 100% aligned |

---

## 1. Soak-Test Campaign & Resource Budgets

| Budget Metric | Measured | Threshold | Status |
|---|---|---|---|
| `peak_rss_mb` | `438.69` | `0 < RSS <= 512.0 MB` | **PASS** |
| `steady_state_rss_growth_mb` | `4.78` | `<= 96.0 MB` | **PASS** |
| `thread_delta` | `1` | `<= 2` | **PASS** |
| `sse_subscriber_leak` | `0` | `== 0` | **PASS** |
| `sse_events_captured` | `20` | `>= 16` | **PASS** |
| `db_growth_kb_per_cycle` | `60.0` | `<= 512.0 KB/cycle` | **PASS** |
| `db_integrity_ok` | `True` | `== True` | **PASS** |
| `core_pipeline_p95_ms` | `254.679` | `<= 2000.0 ms` | **PASS** |
| `full_cycle_p95_ms` | `18043.9` | `<= 30000.0 ms` | **PASS** |
| `api_get_p95_ms` | `20.365` | `<= 250.0 ms` | **PASS** |
| `http_errors` | `0` | `== 0` | **PASS** |

### Stage Job Durations (ms)

| Stage | Count | p50 (ms) | p95 (ms) | Max (ms) |
|---|---|---|---|---|
| `acquisition_core` | 16 | 195.301 | 200.886 | 214.249 |
| `assessment` | 16 | 41.251 | 42.682 | 44.077 |
| `forecast` | 16 | 10.068 | 11.111 | 11.795 |
| `full_cycle` | 16 | 17389.196 | 18043.9 | 20537.33 |
| `publication` | 16 | 17140.653 | 17796.061 | 20272.727 |

---

## 2. Recovery Exercises (Real OS Subprocess `SIGKILL`/`TerminateProcess`)

| Exercise | Child PID | Exit Code | Integrity / Recovery Verification | Status |
|---|---|---|---|---|
| `kill_during_acquisition` | `7184` | `1` | `db_integrity_ok=True, recovered_publication_id=pub-20260510T120000Z-run-acq-base` | **PASS** |
| `kill_during_migration` | `13620` | `1` | `pre_restart_schema_version=2, post_restart_schema_version=5, reapplied_migrations=['0003_forecast_issuance', '0004_incidents_and_deliveries', '0005_publication_manifests'], db_integrity_ok=True` | **PASS** |
| `kill_during_publication` | `24592` | `1` | `stale_staging_cleaned=1, recovered_publication_id=pub-good, killed_release_absent=True` | **PASS** |

---

## 3. Backup / Restore Qualification

- **Transferred Backup SHA-256:** `6aaa7bc6cba49b02e81f0f80f1a0de81acb5d1523c09fb177822f4bb329f080e`
- **Restored `PRAGMA integrity_check`:** `True`

| Run ID | Source Replay Hash | Restored Replay Hash | Identical | Network Access |
|---|---|---|---|---|
| `run-soak-001-quiet` | `cc9ea4ad1d05b8bf...` | `cc9ea4ad1d05b8bf...` | `True` | `False` |
| `run-soak-009-G3_storm` | `b05cec282a682985...` | `b05cec282a682985...` | `True` | `False` |
| `run-soak-016-recovery` | `aaa678e28b9354f4...` | `aaa678e28b9354f4...` | `True` | `False` |

---

## 4. Distribution Parity (`src/` Package vs. Standalone Bundle)

- **Standalone Isolated Import Verified:** `True` (`C:\Users\ahmed\AppData\Local\Temp\smc_standalone_6.1.0_8ef01b9b768c\solar_mission_control\reporting\html_report.py`)

| Check | Package Hash | Standalone Hash | Equal |
|---|---|---|---|
| Scenario `alert_channel_failure` | `2fd3f4ad664935d2...` | `2fd3f4ad664935d2...` | **PASS** |
| Scenario `donki_outage` | `2fd3f4ad664935d2...` | `2fd3f4ad664935d2...` | **PASS** |
| Scenario `goes_partial_channels` | `fdc906b6868da4d5...` | `fdc906b6868da4d5...` | **PASS** |
| Scenario `l1_source_switch` | `0098b4896edbf843...` | `0098b4896edbf843...` | **PASS** |
| Scenario `late_observation_revision` | `2fd3f4ad664935d2...` | `2fd3f4ad664935d2...` | **PASS** |
| Scenario `nominal` | `2fd3f4ad664935d2...` | `2fd3f4ad664935d2...` | **PASS** |
| Scenario `stale_required_inputs` | `d5d045139cb66da1...` | `d5d045139cb66da1...` | **PASS** |
| Render `snapshot_content_hash` | `517e7920adf6b24b...` | `517e7920adf6b24b...` | **PASS** |
| Render `report_txt_sha256` | `673f5e9dfc82a1a0...` | `673f5e9dfc82a1a0...` | **PASS** |
| Render `index_html_sha256` | `6217e6a55aae2e9b...` | `6217e6a55aae2e9b...` | **PASS** |
| Render `series_sha256` | `582b8663f7c7067b...` | `582b8663f7c7067b...` | **PASS** |

---

## 5. Publication Consistency Matrix

| Publication ID | API | Dashboard | Downloads | SSE | Pages Export | Status |
|---|---|---|---|---|---|---|
| `pub-20260510T121000Z-run-pcons-1` | `True` | `True` | `True` | `True` | `True` | **PASS** |
| `pub-20260510T122000Z-run-pcons-2` | `True` | `True` | `True` | `True` | `True` | **PASS** |
| `pub-20260510T123000Z-run-pcons-3` | `True` | `True` | `True` | `True` | `True` | **PASS** |

---

## Scope & Operational Notes

- Upstream NOAA SWPC, NASA DONKI, and alert webhook endpoints during the soak campaign were served over real local loopback HTTP sockets (`127.0.0.1`) so socket transport, caching, raw payload archiving, SQLite WAL persistence, alerting, plotting, PDF/HTML/text rendering, and live HTTP/SSE serving ran end-to-end without external internet flakiness.
- All 3 crash-recovery exercises used real OS child process termination (`Popen.kill()`), followed by cold-start recovery on the persisted runtime/database directory.
