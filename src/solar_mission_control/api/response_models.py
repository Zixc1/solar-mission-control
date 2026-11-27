"""Structured API response envelope helpers."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Dict

from solar_mission_control.publication.serialization import json_safe_value


@dataclass
class HttpResponse:
    status: int
    body: bytes
    content_type: str = "application/json; charset=utf-8"
    headers: Dict[str, str] | None = None


def json_response(status: int, payload: Any, headers: Dict[str, str] | None = None) -> HttpResponse:
    text = json.dumps(json_safe_value(payload), sort_keys=True, allow_nan=False)
    return HttpResponse(status=status, body=text.encode("utf-8"), headers=headers)


def error_response(status: int, message: str, headers: Dict[str, str] | None = None) -> HttpResponse:
    return json_response(status, {"error": message, "status": status}, headers=headers)
