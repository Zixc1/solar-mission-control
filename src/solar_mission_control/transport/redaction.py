"""URL and credential redaction helpers for transport logging and raw metadata."""

from __future__ import annotations

from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

SENSITIVE_QUERY_PARAMS = frozenset({"api_key", "token", "key", "secret", "password", "auth"})


def redact_url(url: str) -> str:
    """Redact sensitive query parameters and webhook path tokens from a URL."""
    if not url:
        return ""
    parts = urlsplit(url)
    query_items = parse_qsl(parts.query, keep_blank_values=True)
    cleaned_query = [
        (k, "[REDACTED]" if k.lower() in SENSITIVE_QUERY_PARAMS else v)
        for k, v in query_items
    ]
    path = parts.path
    lower_host = parts.netloc.lower()
    if "hooks.slack.com" in lower_host and "/services/" in path:
        path = "/services/[REDACTED]"
    elif ("discord.com" in lower_host or "discordapp.com" in lower_host) and "/api/webhooks/" in path:
        segs = path.split("/")
        if len(segs) >= 5:
            segs[-1] = "[REDACTED]"
            path = "/".join(segs)
    elif "api.telegram.org" in lower_host and "/bot" in path:
        segs = path.split("/")
        for idx, seg in enumerate(segs):
            if seg.startswith("bot"):
                segs[idx] = "bot[REDACTED]"
        path = "/".join(segs)
    return urlunsplit((parts.scheme, parts.netloc, path, urlencode(cleaned_query), ""))
