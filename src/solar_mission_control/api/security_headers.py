"""HTTP security response headers with explicit-only CORS (never wildcard '*')."""

from __future__ import annotations

from typing import Dict


def build_security_headers(*, cors_origin: str = "", sensitive: bool = False) -> Dict[str, str]:
    headers: Dict[str, str] = {
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "no-referrer",
        "Permissions-Policy": "geolocation=(), microphone=(), camera=()",
        "Content-Security-Policy": (
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
            "script-src 'self'; connect-src 'self'; frame-ancestors 'none'"
        ),
    }
    if sensitive:
        headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
        headers["Pragma"] = "no-cache"
    origin = (cors_origin or "").strip()
    if origin and origin != "*":
        headers["Access-Control-Allow-Origin"] = origin
        headers["Vary"] = "Origin"
    return headers
