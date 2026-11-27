-- 0001_baseline.sql: Core telemetry, event, and migration metadata tables.

CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    migration_id TEXT NOT NULL UNIQUE,
    checksum TEXT NOT NULL,
    applied_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ts_xray (
    timestamp TEXT NOT NULL,
    satellite TEXT NOT NULL DEFAULT 'GOES',
    flux_short REAL,
    flux_long REAL,
    retrieved_at TEXT,
    provider_issued_at TEXT,
    payload_hash TEXT,
    PRIMARY KEY (timestamp, satellite)
);

CREATE TABLE IF NOT EXISTS ts_protons (
    timestamp TEXT NOT NULL,
    satellite TEXT NOT NULL DEFAULT 'GOES',
    flux_10mev REAL,
    flux_50mev REAL,
    flux_100mev REAL,
    retrieved_at TEXT,
    provider_issued_at TEXT,
    payload_hash TEXT,
    PRIMARY KEY (timestamp, satellite)
);

CREATE TABLE IF NOT EXISTS ts_solar_wind (
    timestamp TEXT NOT NULL,
    source TEXT NOT NULL,
    speed REAL,
    density REAL,
    temperature REAL,
    bz REAL,
    by REAL,
    bt REAL,
    active INTEGER NOT NULL DEFAULT 0,
    retrieved_at TEXT,
    provider_issued_at TEXT,
    payload_hash TEXT,
    PRIMARY KEY (timestamp, source)
);

CREATE TABLE IF NOT EXISTS ts_kp (
    timestamp TEXT PRIMARY KEY,
    kp REAL NOT NULL,
    observation_class TEXT NOT NULL DEFAULT 'observed',
    source TEXT NOT NULL DEFAULT 'NOAA_SWPC',
    retrieved_at TEXT,
    provider_issued_at TEXT,
    payload_hash TEXT
);

CREATE TABLE IF NOT EXISTS ts_dst (
    timestamp TEXT PRIMARY KEY,
    dst REAL NOT NULL,
    source TEXT NOT NULL DEFAULT 'KYOTO_SWPC',
    retrieved_at TEXT,
    provider_issued_at TEXT,
    payload_hash TEXT
);

CREATE TABLE IF NOT EXISTS solar_events (
    event_type TEXT NOT NULL,
    event_id TEXT NOT NULL,
    event_time TEXT,
    payload_json TEXT NOT NULL,
    retrieved_at TEXT NOT NULL,
    payload_hash TEXT,
    PRIMARY KEY (event_type, event_id)
);

CREATE INDEX IF NOT EXISTS idx_solar_wind_ts ON ts_solar_wind(timestamp);
CREATE INDEX IF NOT EXISTS idx_xray_ts ON ts_xray(timestamp);
CREATE INDEX IF NOT EXISTS idx_protons_ts ON ts_protons(timestamp);
CREATE INDEX IF NOT EXISTS idx_events_time ON solar_events(event_time);
