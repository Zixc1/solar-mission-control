"""Synchronous HTTP transport client with cache-before-cooldown ordering and ContextVar capture."""

from __future__ import annotations

import json
import logging
import time
from typing import Any, Callable, Dict, Optional

import requests

from solar_mission_control.core.clock import utcnow_iso
from solar_mission_control.core.exceptions import NetworkDisabledError
from solar_mission_control.domain.enums import TransportStatus
from solar_mission_control.domain.provenance import payload_sha256
from solar_mission_control.processing.timestamps import parse_http_datetime
from solar_mission_control.transport.cache import ResponseCache
from solar_mission_control.transport.capture_context import current_batch, record_fetch_result
from solar_mission_control.transport.circuit_breaker import CircuitBreaker
from solar_mission_control.transport.fetch_result import FetchResult
from solar_mission_control.transport.rate_limits import ProviderRateLimiter
from solar_mission_control.transport.redaction import redact_url
from solar_mission_control.transport.retry_policy import RetryPolicy

logger = logging.getLogger(__name__)


class TransportClient:
    """Synchronous HTTP JSON client separating transport status from product parsing."""

    def __init__(
        self,
        timeout_seconds: int = 20,
        cache: Optional[ResponseCache] = None,
        retry_policy: Optional[RetryPolicy] = None,
        rate_limiter: Optional[ProviderRateLimiter] = None,
        circuit_breaker: Optional[CircuitBreaker] = None,
        network_enabled: bool = True,
        sleep_fn: Callable[[float], None] = time.sleep,
        raw_archive_hook: Optional[Callable[[FetchResult], None]] = None,
        metrics_hook: Optional[Callable[[FetchResult], None]] = None,
    ) -> None:
        self.timeout_seconds = timeout_seconds
        self.cache = cache or ResponseCache()
        self.retry_policy = retry_policy or RetryPolicy()
        self.rate_limiter = rate_limiter or ProviderRateLimiter()
        self.circuit_breaker = circuit_breaker or CircuitBreaker()
        self.network_enabled = network_enabled
        self._sleep = sleep_fn
        self._raw_archive_hook = raw_archive_hook
        self._metrics_hook = metrics_hook
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "SolarMissionControl/6.0"})

    def fetch_json(
        self,
        url: str,
        *,
        provider: str = "",
        product: str = "",
        ttl_seconds: Optional[int] = None,
        use_cache: bool = True,
        params: Optional[Dict[str, Any]] = None,
    ) -> FetchResult:
        """Fetch JSON with exact ordering: batch -> cache -> cooldown -> breaker -> network."""
        cache_key = self._make_key(url, params)
        safe_url = redact_url(cache_key)

        # 1. Single-pass acquisition batch (prevents cache-TTL races)
        batch = current_batch()
        if batch is not None:
            batched = batch.get(cache_key) or batch.get(url)
            if batched is not None:
                record_fetch_result(batched)
                return batched

        # 2. Cache checked BEFORE provider cooldown so valid cached data survives 429 cooldown
        if use_cache:
            cached = self.cache.get(cache_key)
            if cached is not None:
                hit = FetchResult(
                    url=safe_url,
                    status=TransportStatus.CACHED,
                    http_status=cached.http_status,
                    data=cached.data,
                    raw_bytes=cached.raw_bytes,
                    payload_hash=cached.payload_hash,
                    retrieved_at=cached.retrieved_at,
                    provider_issued_at=cached.provider_issued_at,
                    content_type=cached.content_type,
                    from_cache=True,
                    latency_ms=0.0,
                    provider=provider or cached.provider,
                    product=product or cached.product,
                )
                self._finalize(hit)
                return hit

        # 3. Cooldown guard (after cache!)
        if provider and self.rate_limiter.is_in_cooldown(provider):
            res = FetchResult(
                url=safe_url,
                status=TransportStatus.COOLDOWN_SKIPPED,
                retrieved_at=utcnow_iso(),
                error=f"{provider} skipped during HTTP 429 cooldown",
                provider=provider,
                product=product,
            )
            self._finalize(res)
            return res

        # 4. Offline guard
        if not self.network_enabled:
            raise NetworkDisabledError(f"Network access disabled during offline execution: {safe_url}")

        # 5. Circuit breaker
        if provider and self.circuit_breaker.is_open(provider):
            res = FetchResult(
                url=safe_url,
                status=TransportStatus.CIRCUIT_OPEN,
                retrieved_at=utcnow_iso(),
                error=f"{provider} circuit breaker is open",
                provider=provider,
                product=product,
            )
            self._finalize(res)
            return res

        # 6. Network fetch with retries
        last_result: Optional[FetchResult] = None
        for attempt in range(1, self.retry_policy.max_attempts + 1):
            t0 = time.perf_counter()
            try:
                resp = self.session.get(url, params=params, timeout=self.timeout_seconds)
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                retrieved = utcnow_iso()
                provider_issued = parse_http_datetime(resp.headers.get("Last-Modified"))
                ctype = resp.headers.get("Content-Type", "")

                if resp.status_code == 429:
                    if provider:
                        self.rate_limiter.trigger_cooldown(provider)
                    last_result = FetchResult(
                        url=safe_url,
                        status=TransportStatus.RATE_LIMITED,
                        http_status=429,
                        retrieved_at=retrieved,
                        provider_issued_at=provider_issued,
                        content_type=ctype,
                        latency_ms=elapsed_ms,
                        error="HTTP 429 rate limited",
                        provider=provider,
                        product=product,
                    )
                    if self.retry_policy.should_retry_status(429, attempt) and provider != "donki":
                        self._sleep(self.retry_policy.delay_for_attempt(attempt, resp.headers.get("Retry-After")))
                        continue
                    break

                if resp.status_code >= 400:
                    last_result = FetchResult(
                        url=safe_url,
                        status=TransportStatus.HTTP_ERROR,
                        http_status=resp.status_code,
                        retrieved_at=retrieved,
                        provider_issued_at=provider_issued,
                        content_type=ctype,
                        latency_ms=elapsed_ms,
                        error=f"HTTP {resp.status_code}",
                        provider=provider,
                        product=product,
                    )
                    if self.retry_policy.should_retry_status(resp.status_code, attempt):
                        self._sleep(self.retry_policy.delay_for_attempt(attempt))
                        continue
                    break

                raw_bytes = resp.content
                p_hash = payload_sha256(raw_bytes)
                try:
                    parsed = resp.json()
                except (ValueError, json.JSONDecodeError) as exc:
                    last_result = FetchResult(
                        url=safe_url,
                        status=TransportStatus.HTTP_ERROR,
                        http_status=resp.status_code,
                        raw_bytes=raw_bytes,
                        payload_hash=p_hash,
                        retrieved_at=retrieved,
                        provider_issued_at=provider_issued,
                        content_type=ctype,
                        latency_ms=elapsed_ms,
                        error=f"Invalid JSON payload: {exc}",
                        provider=provider,
                        product=product,
                    )
                    break

                success = FetchResult(
                    url=safe_url,
                    status=TransportStatus.OK,
                    http_status=resp.status_code,
                    data=parsed,
                    raw_bytes=raw_bytes,
                    payload_hash=p_hash,
                    retrieved_at=retrieved,
                    provider_issued_at=provider_issued,
                    content_type=ctype,
                    from_cache=False,
                    latency_ms=elapsed_ms,
                    provider=provider,
                    product=product,
                )
                if provider:
                    self.circuit_breaker.record_success(provider)
                if use_cache:
                    self.cache.set(cache_key, success, ttl_seconds=ttl_seconds)
                if self._raw_archive_hook is not None:
                    self._raw_archive_hook(success)
                self._finalize(success)
                return success

            except requests.Timeout as exc:
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                last_result = FetchResult(
                    url=safe_url,
                    status=TransportStatus.TIMEOUT,
                    retrieved_at=utcnow_iso(),
                    latency_ms=elapsed_ms,
                    error=f"Timeout: {exc}",
                    provider=provider,
                    product=product,
                )
                if attempt < self.retry_policy.max_attempts:
                    self._sleep(self.retry_policy.delay_for_attempt(attempt))
                    continue
                break
            except requests.RequestException as exc:
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                last_result = FetchResult(
                    url=safe_url,
                    status=TransportStatus.NETWORK_ERROR,
                    retrieved_at=utcnow_iso(),
                    latency_ms=elapsed_ms,
                    error=f"NetworkError: {type(exc).__name__}",
                    provider=provider,
                    product=product,
                )
                if attempt < self.retry_policy.max_attempts:
                    self._sleep(self.retry_policy.delay_for_attempt(attempt))
                    continue
                break

        assert last_result is not None
        if provider:
            self.circuit_breaker.record_failure(provider)
        self._finalize(last_result)
        return last_result

    def close(self) -> None:
        self.session.close()

    def _finalize(self, result: FetchResult) -> None:
        record_fetch_result(result)
        if self._metrics_hook is not None:
            self._metrics_hook(result)

    @staticmethod
    def _make_key(url: str, params: Optional[Dict[str, Any]]) -> str:
        if not params:
            return url
        qs = "&".join(f"{k}={params[k]}" for k in sorted(params))
        sep = "&" if "?" in url else "?"
        return f"{url}{sep}{qs}"
