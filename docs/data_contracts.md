# Data Contracts

Solar Mission Control enforces four distinct outcome layers:
1. **Transport (`FetchResult`)**: HTTP/network status (`OK`, `CACHED`, `RATE_LIMITED`, `COOLDOWN_SKIPPED`, `HTTP_ERROR`, `NETWORK_ERROR`, `TIMEOUT`, `CIRCUIT_OPEN`, `NETWORK_DISABLED`).
2. **Product (`ProductResult`)**: Schema validation outcome (`VALID`, `EMPTY`, `INVALID_SCHEMA`, `DEGRADED`, `UNAVAILABLE`, `SKIPPED`).
3. **Observation (`Measurement`)**: Physical unit, coordinate frame, `observation_time`, `retrieved_at`, `provider_issued_at`, `quality_status`, `quality_flags`, and `payload_hash`.
4. **Assessment (`RiskAssessment`)**: `AVAILABLE`, `PARTIAL`, or `UNAVAILABLE` with explicit `missing_components`.
