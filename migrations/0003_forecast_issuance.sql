-- 0003_forecast_issuance.sql: Immutable forecast issuance records & external forecast archive.

CREATE TABLE IF NOT EXISTS ts_forecast_issuance (
    forecast_id TEXT NOT NULL,
    horizon_hours INTEGER NOT NULL,
    model_id TEXT NOT NULL,
    model_version TEXT NOT NULL,
    model_stage TEXT NOT NULL DEFAULT 'OPERATIONAL',
    configuration_hash TEXT NOT NULL,
    input_snapshot_id TEXT NOT NULL,
    issued_at TEXT NOT NULL,
    target_start TEXT NOT NULL,
    target_end TEXT NOT NULL,
    target_semantics TEXT NOT NULL,
    selected_l1_source TEXT,
    selection_reason TEXT,
    dst_nt REAL,
    kp_estimate REAL,
    kp_target_semantics TEXT NOT NULL,
    ensemble_mean_minus_std_nt REAL,
    ensemble_mean_plus_std_nt REAL,
    ensemble_spread_nt REAL,
    ensemble_spread_interpretation TEXT NOT NULL DEFAULT 'member_disagreement_diagnostic_only',
    conformal_lower_nt REAL,
    conformal_upper_nt REAL,
    inputs_json TEXT NOT NULL DEFAULT '{}',
    members_json TEXT NOT NULL DEFAULT '{}',
    PRIMARY KEY (forecast_id, horizon_hours)
);

CREATE TABLE IF NOT EXISTS ts_external_forecasts (
    provider TEXT NOT NULL,
    product TEXT NOT NULL,
    issued_at TEXT NOT NULL,
    target_start TEXT NOT NULL,
    target_end TEXT NOT NULL,
    target_semantics TEXT NOT NULL,
    value REAL,
    retrieved_at TEXT,
    payload_hash TEXT,
    PRIMARY KEY (provider, product, issued_at, target_start)
);

CREATE INDEX IF NOT EXISTS idx_forecast_issued ON ts_forecast_issuance(issued_at);
CREATE INDEX IF NOT EXISTS idx_forecast_target ON ts_forecast_issuance(target_start);
CREATE INDEX IF NOT EXISTS idx_forecast_model ON ts_forecast_issuance(model_id, model_version);
CREATE INDEX IF NOT EXISTS idx_ext_forecast_target ON ts_external_forecasts(product, target_start);
