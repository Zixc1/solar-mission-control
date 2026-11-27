# Provenance Model

Every displayed measurement includes:
- `observation_time`: Upstream timestamp of the physical phenomenon.
- `provider_issued_at`: Upstream issuance / HTTP `Last-Modified` timestamp (`None` when not supplied — never fabricated).
- `retrieved_at`: Clock timestamp when fetched.
- `first_seen_at`: First observation availability timestamp for Kp/Dst versioned records.
- `source`, `product`, `units`, `coordinate_frame`, `quality_status`, `quality_flags`, `payload_hash`.

Despiked L1 solar wind samples preserve raw vs cleaned values in `ts_despike_log`.
