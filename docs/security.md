# Security Architecture

- **Private/Published Boundary**: Databases, raw archives, run configs, and secrets stay under `private/`; HTTP serves only `published/` after symlink resolution checks.
- **Canonical Path Pre-Validation**: Rejects `..`, `%2e%2e`, `%2f`, `//`, `\\`, NUL bytes, and oversized URLs before authentication or routing.
- **Authentication & CORS**: Loopback default; non-loopback requires `SMC_API_TOKEN` checked via `hmac.compare_digest`. Wildcard CORS is disallowed.
- **Service Worker**: `service-worker.js` caches only `/static/` UI shell assets and explicitly skips `/api/*`, `/events`, `/metrics`, `/releases/*`, and authorized requests.
