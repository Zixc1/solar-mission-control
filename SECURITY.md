# Security Policy

## Reporting a Vulnerability

Please report security issues privately to the maintainer:

- Contact: `ahmed.abdo@science.tanta.edu.eg`

Do not open public issues containing exploit payloads, credentials, or production deployment details.

## Security Architecture Invariants

Solar Mission Control 6.0 enforces the following security boundaries:

1. **Private vs. Published Separation**: SQLite databases (`telemetry.db`, `operations.db`, `alerts.db`), raw payload archives, credentials, configuration files, and run staging directories live strictly under `smc-runtime/private/` and are never served over HTTP.
2. **Loopback-First Binding**: The HTTP service binds to `127.0.0.1` by default. Any non-loopback bind requires a non-empty `SMC_API_TOKEN`.
3. **Read-Only GET Semantics**: `GET` endpoints read published state or archived records only. They never train models, mutate operational state, or trigger network ingestion.
4. **Canonical Path Validation & Symlink Confinement**: Ambiguous paths, dot-segments, NUL bytes, and symlinks resolving outside `published/` are rejected prior to authentication and routing.
5. **No Wildcard CORS**: Cross-origin headers are omitted unless an explicit `SMC_CORS_ORIGIN` is configured.
6. **Service Worker Hygiene**: `service-worker.js` caches only static UI shell assets and explicitly refuses to cache `/api/*`, `/events`, or authenticated responses.
7. **Secret Redaction**: Webhook URLs, bot tokens, routing keys, NASA API keys, and bearer tokens are redacted before logging, dry-run output, dead-letter persistence, or configuration snapshotting.
8. **Strict Response Headers**: Sensitive routes emit `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Permissions-Policy`, and a strict `Content-Security-Policy`.
