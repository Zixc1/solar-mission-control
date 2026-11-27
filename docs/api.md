# HTTP API & Streaming Reference

All `GET` routes are strictly read-only over `PublishedState` or archive tables:
- `GET /health`, `/api/health` — offline liveness check
- `GET /ready`, `/api/ready` — SQLite + published state readiness
- `GET /api/snapshot`, `/api/telemetry`, `/api/nowcast` — published immutable state
- `POST /api/admin/nowcast/recompute` — authenticated recomputation (`405` on GET)
- `GET /api/verification`, `/api/verification/dashboard` — verification summary & HTML table
- `GET /api/incidents`, `POST /api/incidents/<id>/acknowledge`
- `GET /api/alerts`, `/api/alerts/dead-letter`
- `GET /events` — Server-Sent Events stream with `Last-Event-ID` replay
- `GET /metrics` — Prometheus exposition
