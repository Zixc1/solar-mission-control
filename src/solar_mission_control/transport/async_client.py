"""Async HTTP prefetch client populating AcquisitionBatch safely across coroutines."""

from __future__ import annotations

import asyncio
import json
import time
from typing import Dict, Iterable, Optional, Tuple

from solar_mission_control.core.clock import utcnow_iso
from solar_mission_control.core.exceptions import NetworkDisabledError
from solar_mission_control.domain.enums import TransportStatus
from solar_mission_control.domain.provenance import payload_sha256
from solar_mission_control.processing.timestamps import parse_http_datetime
from solar_mission_control.transport.capture_context import record_fetch_result
from solar_mission_control.transport.client import TransportClient
from solar_mission_control.transport.fetch_result import AcquisitionBatch, FetchResult
from solar_mission_control.transport.redaction import redact_url

try:
    import aiohttp  # type: ignore[import-not-found]
    HAS_AIOHTTP = True
except ImportError:  # pragma: no cover
    aiohttp = None
    HAS_AIOHTTP = False


class AsyncTransportClient:
    """Prefetches multiple provider URLs concurrently into an AcquisitionBatch."""

    def __init__(self, sync_client: TransportClient, concurrency: int = 6) -> None:
        self.sync_client = sync_client
        self.concurrency = max(1, int(concurrency))

    async def fetch_json_async(
        self,
        url: str,
        *,
        provider: str = "",
        product: str = "",
        ttl_seconds: Optional[int] = None,
        session: Optional[object] = None,
    ) -> FetchResult:
        """Fetch one URL asynchronously (cache checked before cooldown; respects offline mode)."""
        safe_url = redact_url(url)
        cached = self.sync_client.cache.get(url)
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
                provider=provider or cached.provider,
                product=product or cached.product,
            )
            record_fetch_result(hit)
            return hit

        if provider and self.sync_client.rate_limiter.is_in_cooldown(provider):
            res = FetchResult(
                url=safe_url,
                status=TransportStatus.COOLDOWN_SKIPPED,
                retrieved_at=utcnow_iso(),
                error=f"{provider} skipped during HTTP 429 cooldown",
                provider=provider,
                product=product,
            )
            record_fetch_result(res)
            return res

        if not self.sync_client.network_enabled:
            raise NetworkDisabledError(f"Network disabled for async fetch: {safe_url}")

        if not HAS_AIOHTTP or session is None:
            return await asyncio.to_thread(
                self.sync_client.fetch_json,
                url,
                provider=provider,
                product=product,
                ttl_seconds=ttl_seconds,
            )

        t0 = time.perf_counter()
        try:
            async with session.get(url, timeout=self.sync_client.timeout_seconds) as resp:  # type: ignore[attr-defined]
                raw_bytes = await resp.read()
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                retrieved = utcnow_iso()
                provider_issued = parse_http_datetime(resp.headers.get("Last-Modified"))
                ctype = resp.headers.get("Content-Type", "")
                if resp.status == 429:
                    if provider:
                        self.sync_client.rate_limiter.trigger_cooldown(provider)
                    res = FetchResult(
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
                    record_fetch_result(res)
                    return res
                if resp.status >= 400:
                    res = FetchResult(
                        url=safe_url,
                        status=TransportStatus.HTTP_ERROR,
                        http_status=resp.status,
                        retrieved_at=retrieved,
                        provider_issued_at=provider_issued,
                        content_type=ctype,
                        latency_ms=elapsed_ms,
                        error=f"HTTP {resp.status}",
                        provider=provider,
                        product=product,
                    )
                    record_fetch_result(res)
                    return res
                parsed = json.loads(raw_bytes.decode("utf-8"))
                p_hash = payload_sha256(raw_bytes)
                res = FetchResult(
                    url=safe_url,
                    status=TransportStatus.OK,
                    http_status=resp.status,
                    data=parsed,
                    raw_bytes=raw_bytes,
                    payload_hash=p_hash,
                    retrieved_at=retrieved,
                    provider_issued_at=provider_issued,
                    content_type=ctype,
                    latency_ms=elapsed_ms,
                    provider=provider,
                    product=product,
                )
                self.sync_client.cache.set(url, res, ttl_seconds=ttl_seconds)
                if self.sync_client._raw_archive_hook is not None:
                    self.sync_client._raw_archive_hook(res)
                record_fetch_result(res)
                return res
        except Exception as exc:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            res = FetchResult(
                url=safe_url,
                status=TransportStatus.NETWORK_ERROR,
                retrieved_at=utcnow_iso(),
                latency_ms=elapsed_ms,
                error=f"{type(exc).__name__}: {exc}",
                provider=provider,
                product=product,
            )
            record_fetch_result(res)
            return res

    async def prefetch_batch(
        self,
        targets: Iterable[Tuple[str, str, str]],
    ) -> AcquisitionBatch:
        """Fetch ``(url, provider, product)`` tuples into one AcquisitionBatch."""
        batch = AcquisitionBatch()
        sem = asyncio.Semaphore(self.concurrency)
        target_list = list(targets)
        if not target_list:
            return batch

        if HAS_AIOHTTP and self.sync_client.network_enabled:
            async with aiohttp.ClientSession(headers={"User-Agent": "SolarMissionControl/6.0"}) as sess:
                async def _one(url: str, provider: str, product: str) -> None:
                    async with sem:
                        res = await self.fetch_json_async(url, provider=provider, product=product, session=sess)
                        batch.put(url, res)

                await asyncio.gather(*(_one(u, p, pr) for u, p, pr in target_list))
        else:
            for u, p, pr in target_list:
                res = await self.fetch_json_async(u, provider=p, product=pr)
                batch.put(u, res)
        return batch
