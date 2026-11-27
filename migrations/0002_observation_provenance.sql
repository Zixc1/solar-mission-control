-- 0002_observation_provenance.sql: Immutable observation versions & despike audit trail.
-- Design rule: legacy rows without availability provenance carry availability_status='UNKNOWN_LEGACY'
-- and NULL first_seen_at / provider_issued_at (never fabricated).

CREATE TABLE IF NOT EXISTS ts_observation_versions (
    version_id INTEGER PRIMARY KEY AUTOINCREMENT,
    product TEXT NOT NULL,
    source TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    target_start TEXT NOT NULL,
    target_end TEXT,
    value REAL NOT NULL,
    observation_class TEXT NOT NULL DEFAULT 'observed',
    provider_issued_at TEXT,
    retrieved_at TEXT,
    first_seen_at TEXT,
    availability_status TEXT NOT NULL DEFAULT 'KNOWN',
    quality_status TEXT NOT NULL DEFAULT 'VALID',
    quality_flags_json TEXT NOT NULL DEFAULT '[]',
    payload_hash TEXT,
    UNIQUE (product, source, target_start, value, observation_class, availability_status)
);

CREATE TABLE IF NOT EXISTS ts_dst_versions (
    revision_id INTEGER PRIMARY KEY AUTOINCREMENT,
    observed_at TEXT NOT NULL,
    dst REAL NOT NULL,
    source TEXT NOT NULL DEFAULT 'KYOTO_SWPC',
    provider_issued_at TEXT,
    retrieved_at TEXT,
    first_seen_at TEXT,
    availability_status TEXT NOT NULL DEFAULT 'KNOWN',
    payload_hash TEXT,
    UNIQUE (observed_at, dst, source, availability_status)
);

CREATE TABLE IF NOT EXISTS ts_despike_log (
    edit_id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    observation_time TEXT NOT NULL,
    field_name TEXT NOT NULL,
    raw_value REAL,
    cleaned_value REAL,
    method TEXT NOT NULL,
    recorded_at TEXT NOT NULL,
    UNIQUE (source, observation_time, field_name, raw_value, cleaned_value, method)
);

CREATE INDEX IF NOT EXISTS idx_obs_ver_product_first_seen ON ts_observation_versions(product, first_seen_at);
CREATE INDEX IF NOT EXISTS idx_obs_ver_target ON ts_observation_versions(product, target_start);
CREATE INDEX IF NOT EXISTS idx_dst_ver_first_seen ON ts_dst_versions(first_seen_at);
CREATE INDEX IF NOT EXISTS idx_dst_ver_obs ON ts_dst_versions(observed_at);
CREATE INDEX IF NOT EXISTS idx_despike_obs_time ON ts_despike_log(observation_time);
