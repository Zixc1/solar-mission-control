-- 0004_incidents_and_deliveries.sql: Persistent alert incident lifecycle & delivery audit.

CREATE TABLE IF NOT EXISTS alert_incidents (
    incident_id TEXT PRIMARY KEY,
    fingerprint TEXT NOT NULL,
    kind TEXT NOT NULL,
    title TEXT NOT NULL,
    status TEXT NOT NULL,
    scientific_severity TEXT,
    data_quality_severity TEXT NOT NULL,
    opened_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    resolved_at TEXT,
    acknowledged_at TEXT,
    acknowledged_by TEXT,
    expires_at TEXT,
    evidence_window_start TEXT,
    evidence_window_end TEXT,
    selected_source TEXT,
    measurement_quality TEXT NOT NULL,
    assessment_status TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    details_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS alert_deliveries (
    delivery_id TEXT PRIMARY KEY,
    incident_id TEXT NOT NULL,
    channel TEXT NOT NULL,
    dedupe_key TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    last_attempt_at TEXT,
    target_redacted TEXT NOT NULL,
    error TEXT,
    response_code INTEGER,
    FOREIGN KEY (incident_id) REFERENCES alert_incidents(incident_id)
);

CREATE TABLE IF NOT EXISTS alert_dead_letters (
    dead_letter_id TEXT PRIMARY KEY,
    incident_id TEXT NOT NULL,
    channel TEXT NOT NULL,
    target_redacted TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    failure_reason TEXT NOT NULL,
    created_at TEXT NOT NULL,
    replayed_at TEXT,
    replay_operator TEXT,
    replay_status TEXT
);

CREATE INDEX IF NOT EXISTS idx_incidents_fp_status ON alert_incidents(fingerprint, status);
CREATE INDEX IF NOT EXISTS idx_deliveries_incident ON alert_deliveries(incident_id);
CREATE INDEX IF NOT EXISTS idx_dead_letter_created ON alert_dead_letters(created_at);
