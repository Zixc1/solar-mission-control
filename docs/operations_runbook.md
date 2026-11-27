# Operations Runbook

1. **Routine Health**: `smc health` or `GET /api/ready` + `GET /metrics`.
2. **Database Backup & Restore**: `smc backup --db smc-runtime/private/databases/telemetry.db --dest backup.db` (uses native SQLite online backup + `PRAGMA integrity_check`).
3. **Outage Verification**: Run `smc simulate --scenario donki_outage` or `stale_required_inputs` after config changes.
4. **Incident Replay**: If an operator discrepancy arises, run `smc replay --run-id <RUN_ID>` and compare `assessment_hash` against stored `operational_runs`.
5. **Standalone Export**: Run `python tools/build_standalone.py && python tools/validate_distribution.py` after any edit under `src/`.
