-- 0005_publication_manifests.sql: Run provenance and atomic publication manifests.

CREATE TABLE IF NOT EXISTS operational_runs (
    run_id TEXT PRIMARY KEY,
    started_at TEXT NOT NULL,
    completed_at TEXT,
    status TEXT NOT NULL,
    configuration_hash TEXT NOT NULL,
    input_manifest_json TEXT NOT NULL DEFAULT '{}',
    configuration_redacted_json TEXT NOT NULL DEFAULT '{}',
    assessment_hash TEXT,
    assessment_json TEXT,
    forecasts_json TEXT,
    publication_id TEXT
);

CREATE TABLE IF NOT EXISTS publication_manifests (
    publication_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    published_at TEXT NOT NULL,
    configuration_hash TEXT NOT NULL,
    content_hash TEXT NOT NULL,
    public_artifacts INTEGER NOT NULL DEFAULT 0,
    manifest_json TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_runs_started ON operational_runs(started_at);
CREATE INDEX IF NOT EXISTS idx_pub_published_at ON publication_manifests(published_at);
