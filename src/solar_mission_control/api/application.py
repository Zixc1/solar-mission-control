"""Dual-profile HTTP application (stdlib ThreadingHTTPServer + optional FastAPI ASGI factory)."""

from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Dict, Mapping, Optional, Tuple

from solar_mission_control.api.authentication import is_authenticated, requires_token_for_host
from solar_mission_control.api.authorization import is_authorized
from solar_mission_control.api.dependencies import ApiDependencies
from solar_mission_control.api.request_limits import validate_and_canonicalize_path, validate_content_length
from solar_mission_control.api.response_models import HttpResponse, error_response
from solar_mission_control.api.routes import (
    handle_acknowledge_incident,
    handle_get_nowcast,
    handle_health,
    handle_list_alerts,
    handle_list_dead_letters,
    handle_list_events,
    handle_list_incidents,
    handle_metrics,
    handle_readiness,
    handle_recompute_nowcast,
    handle_snapshot,
    handle_telemetry,
    handle_verification_html,
    handle_verification_json,
)
from solar_mission_control.api.security_headers import build_security_headers
from solar_mission_control.api.static_artifacts import resolve_published_artifact_with_publication
from solar_mission_control.core.exceptions import SecurityPolicyError
from solar_mission_control.streaming.sse import iter_sse_chunks
from solar_mission_control.version import VERSION


class MissionControlRouter:
    """Pure framework-agnostic request router enforcing security invariants before dispatch."""

    def __init__(self, deps: ApiDependencies) -> None:
        self.deps = deps

    def dispatch(
        self,
        method: str,
        raw_target: str,
        headers: Mapping[str, str],
        content_length: int = 0,
    ) -> HttpResponse:
        t0 = time.perf_counter()
        self.deps.metrics.inc("http_requests_total")
        sec_headers = build_security_headers(
            cors_origin=self.deps.config.service.cors_origin,
            sensitive=True,
        )
        route_label = "invalid"
        artifact_pub_id: Optional[str] = None
        try:
            canonical = validate_and_canonicalize_path(
                raw_target, max_path_length=self.deps.config.service.max_path_length
            )
            validate_content_length(content_length, max_body_bytes=self.deps.config.service.max_request_body_bytes)
        except SecurityPolicyError as exc:
            code = 414 if str(exc).startswith("414") else (413 if str(exc).startswith("413") else 400)
            self.deps.metrics.observe_api_latency(route_label, (time.perf_counter() - t0) * 1000.0)
            return error_response(code, str(exc), headers=sec_headers)

        route_label = canonical
        auth_ok = is_authenticated(headers, self.deps.config.service.api_token)
        if not is_authorized(canonical, method, auth_ok, self.deps.config):
            self.deps.metrics.observe_api_latency(route_label, (time.perf_counter() - t0) * 1000.0)
            return error_response(401, "Unauthorized: valid bearer token required", headers=sec_headers)

        if canonical in {"/health", "/api/health"}:
            resp = handle_health(self.deps)
        elif canonical in {"/ready", "/api/ready"}:
            resp = handle_readiness(self.deps)
        elif canonical == "/api/telemetry":
            resp = handle_telemetry(self.deps)
        elif canonical == "/api/snapshot":
            resp = handle_snapshot(self.deps)
        elif canonical == "/api/nowcast":
            resp = handle_get_nowcast(self.deps)
        elif canonical == "/api/admin/nowcast/recompute":
            resp = handle_recompute_nowcast(self.deps, method)
        elif canonical == "/api/verification":
            resp = handle_verification_json(self.deps)
        elif canonical == "/api/verification/dashboard":
            resp = handle_verification_html(self.deps)
        elif canonical == "/api/incidents":
            resp = handle_list_incidents(self.deps)
        elif canonical.startswith("/api/incidents/") and canonical.endswith("/acknowledge"):
            inc_id = canonical.split("/")[3]
            resp = handle_acknowledge_incident(self.deps, method, inc_id)
        elif canonical == "/api/alerts":
            resp = handle_list_alerts(self.deps)
        elif canonical == "/api/alerts/dead-letter":
            resp = handle_list_dead_letters(self.deps)
        elif canonical == "/api/events":
            resp = handle_list_events(self.deps)
        elif canonical == "/metrics":
            resp = handle_metrics(self.deps)
        elif canonical == "/events":
            last_id = {k.lower(): v for k, v in headers.items()}.get("last-event-id")
            chunks = list(
                iter_sse_chunks(
                    self.deps.event_bus,
                    last_event_id=last_id,
                    heartbeat_seconds=0.05,
                    snapshot_only=True,
                )
            )
            resp = HttpResponse(status=200, body=b"".join(chunks), content_type="text/event-stream; charset=utf-8")
        else:
            status_code, file_path, mime, artifact_pub_id = resolve_published_artifact_with_publication(
                self.deps.artifact_policy, canonical, authenticated=auth_ok
            )
            if status_code != 200 or file_path is None:
                resp = error_response(status_code, mime)
            else:
                resp = HttpResponse(status=200, body=file_path.read_bytes(), content_type=mime)

        merged = build_security_headers(
            cors_origin=self.deps.config.service.cors_origin,
            sensitive=canonical.startswith("/api/") or canonical in {"/events", "/metrics"},
        )
        pub_id = artifact_pub_id or (self.deps.published_state.publication_id if self.deps.published_state is not None else None)
        if pub_id:
            merged["X-SMC-Publication-ID"] = pub_id
        if resp.headers:
            merged.update(resp.headers)
        resp.headers = merged
        self.deps.metrics.observe_api_latency(route_label, (time.perf_counter() - t0) * 1000.0)
        return resp


class MissionControlHTTPServer:
    """Standalone loopback-first HTTP + SSE server built on stdlib ThreadingHTTPServer."""

    def __init__(self, deps: ApiDependencies) -> None:
        self.deps = deps
        self.router = MissionControlRouter(deps)
        self._httpd: Optional[ThreadingHTTPServer] = None
        self._thread: Optional[threading.Thread] = None

    def start(self, host: Optional[str] = None, port: Optional[int] = None) -> Tuple[str, int]:
        bind_host = host or self.deps.config.service.host
        bind_port = self.deps.config.service.port if port is None else port
        if not requires_token_for_host(bind_host, self.deps.config.service.api_token):
            pass  # Loopback without token is explicitly permitted for standalone
        elif not self.deps.config.service.api_token and bind_host not in {"127.0.0.1", "localhost", "::1"}:
            raise SecurityPolicyError("Refusing non-loopback bind without SMC_API_TOKEN")

        router = self.router
        deps = self.deps

        class _Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_GET(self) -> None:
                # Special streaming handling for long-lived /events when requested with live Accept
                hdrs = {k: v for k, v in self.headers.items()}
                try:
                    canon = validate_and_canonicalize_path(self.path, deps.config.service.max_path_length)
                except SecurityPolicyError as exc:
                    self._send(error_response(400, str(exc)))
                    return
                if canon == "/events" and not self.headers.get("X-SMC-SSE-Snapshot"):
                    auth_ok = is_authenticated(hdrs, deps.config.service.api_token)
                    if not is_authorized(canon, "GET", auth_ok, deps.config):
                        self._send(error_response(401, "Unauthorized"))
                        return
                    self.send_response(200)
                    for hk, hv in build_security_headers(cors_origin=deps.config.service.cors_origin, sensitive=True).items():
                        self.send_header(hk, hv)
                    if deps.published_state is not None:
                        self.send_header("X-SMC-Publication-ID", deps.published_state.publication_id)
                    self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                    self.send_header("Connection", "close")
                    self.end_headers()
                    last_id = self.headers.get("Last-Event-ID")
                    try:
                        for chunk in iter_sse_chunks(deps.event_bus, last_event_id=last_id, heartbeat_seconds=1.0):
                            self.wfile.write(chunk)
                            self.wfile.flush()
                    except (BrokenPipeError, ConnectionResetError, OSError):
                        return
                    return
                self._send(router.dispatch("GET", self.path, hdrs, 0))

            def do_POST(self) -> None:
                hdrs = {k: v for k, v in self.headers.items()}
                clen = int(self.headers.get("Content-Length") or 0)
                if clen > 0 and clen <= deps.config.service.max_request_body_bytes:
                    _ = self.rfile.read(clen)
                self._send(router.dispatch("POST", self.path, hdrs, clen))

            def log_message(self, format: str, *args: object) -> None:
                return

            def _send(self, resp: HttpResponse) -> None:
                self.send_response(resp.status)
                for hk, hv in (resp.headers or {}).items():
                    self.send_header(hk, hv)
                self.send_header("Content-Type", resp.content_type)
                self.send_header("Content-Length", str(len(resp.body)))
                self.end_headers()
                self.wfile.write(resp.body)

        self._httpd = ThreadingHTTPServer((bind_host, bind_port), _Handler)
        actual_host, actual_port = self._httpd.server_address[:2]
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()
        return str(actual_host), int(actual_port)

    def stop(self) -> None:
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None


def create_fastapi_app(deps: ApiDependencies) -> object:
    """Optional FastAPI ASGI factory for the Service deployment profile."""
    from fastapi import FastAPI, Request, Response  # type: ignore[import-not-found]
    from fastapi.responses import StreamingResponse  # type: ignore[import-not-found]

    router = MissionControlRouter(deps)
    app = FastAPI(title="Solar Mission Control 6.2", version=VERSION)

    @app.api_route("/{full_path:path}", methods=["GET", "POST"])
    async def catch_all(request: Request, full_path: str) -> Response:
        if request.url.path == "/events":
            last_id = request.headers.get("Last-Event-ID")
            sse_headers = {}
            if deps.published_state is not None:
                sse_headers["X-SMC-Publication-ID"] = deps.published_state.publication_id
            return StreamingResponse(
                iter_sse_chunks(deps.event_bus, last_event_id=last_id),
                media_type="text/event-stream",
                headers=sse_headers,
            )
        clen = int(request.headers.get("content-length") or 0)
        res = router.dispatch(request.method, str(request.url.path), dict(request.headers), clen)
        return Response(content=res.body, status_code=res.status, headers=res.headers or {}, media_type=res.content_type)

    return app
