# Migration Guide from v5.8 / v5.9

Convert legacy v5.x SQLite telemetry databases without fabricating provenance:

```bash
python tools/convert_legacy_database.py --src solar_telemetry.db --dest smc-runtime/private/databases/telemetry.db
```

Rows imported from v5.x `ts_kp` and `ts_dst` without `first_seen_at` are recorded with `availability_status = 'UNKNOWN_LEGACY'` and `first_seen_at = NULL`, `provider_issued_at = NULL`, and are excluded from strict verification unless `--allow-legacy` is explicitly passed.
