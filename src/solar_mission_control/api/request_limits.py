"""Canonical HTTP path normalization and request size limit enforcement BEFORE auth/routing."""

from __future__ import annotations

from urllib.parse import unquote

from solar_mission_control.core.exceptions import SecurityPolicyError


def validate_and_canonicalize_path(raw_target: str, max_path_length: int = 512) -> str:
    """Reject ambiguous encodings, traversal, NUL bytes, backslashes, and oversized paths."""
    if not raw_target:
        return "/"
    if len(raw_target) > max_path_length:
        raise SecurityPolicyError("414 Request URI exceeds maximum allowed length")

    path_only = raw_target.split("?", 1)[0].split("#", 1)[0]
    if "\x00" in path_only or "\\" in path_only:
        raise SecurityPolicyError("400 Ambiguous or invalid path characters")

    lowered = path_only.lower()
    # Reject double-encoded or percent-encoded separators/traversal before unquoting
    for forbidden in ("%2e%2e", "%2f", "%5c", "%00", ".."):
        if forbidden in lowered:
            raise SecurityPolicyError("400 Traversal or encoded separator rejected")

    decoded = unquote(path_only)
    if "\x00" in decoded or "\\" in decoded or ".." in decoded.split("/"):
        raise SecurityPolicyError("400 Path traversal rejected")
    if "//" in decoded:
        raise SecurityPolicyError("400 Ambiguous double-slash path rejected")

    if not decoded.startswith("/"):
        decoded = "/" + decoded
    return decoded


def validate_content_length(content_length: int, max_body_bytes: int = 65536) -> None:
    if content_length < 0:
        raise SecurityPolicyError("400 Invalid Content-Length")
    if content_length > max_body_bytes:
        raise SecurityPolicyError("413 Request body exceeds maximum limit")
