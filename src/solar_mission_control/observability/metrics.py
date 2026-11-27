"""Operational observability metrics registry with Prometheus exposition."""

from __future__ import annotations

from threading import Lock
from typing import Dict, Optional


class MetricsRegistry:
    """Tracks operational counters & gauges (latency, cache hits, schema errors, L1 switches)."""

    def __init__(self) -> None:
        self._lock = Lock()
        self.counters: Dict[str, int] = {
            "http_requests_total": 0,
            "cache_hits_total": 0,
            "cache_misses_total": 0,
            "schema_validation_failures_total": 0,
            "l1_source_switches_total": 0,
            "forecast_issuance_failures_total": 0,
            "alert_deliveries_sent_total": 0,
            "alert_deliveries_failed_total": 0,
        }
        self.provider_latency_ms: Dict[str, float] = {}
        self.measurement_age_seconds: Dict[str, float] = {}
        self.valid_observations: Dict[str, int] = {}

    def inc(self, name: str, amount: int = 1) -> None:
        with self._lock:
            self.counters[name] = self.counters.get(name, 0) + int(amount)

    def observe_provider_fetch(self, provider: str, latency_ms: float, from_cache: bool) -> None:
        with self._lock:
            self.provider_latency_ms[provider] = round(float(latency_ms), 2)
            if from_cache:
                self.counters["cache_hits_total"] += 1
            else:
                self.counters["cache_misses_total"] += 1

    def set_measurement_age(self, key: str, age_seconds: Optional[float]) -> None:
        if age_seconds is None:
            return
        with self._lock:
            self.measurement_age_seconds[key] = round(float(age_seconds), 2)

    def set_valid_observations(self, product: str, count: int) -> None:
        with self._lock:
            self.valid_observations[product] = int(count)

    def snapshot(self) -> Dict[str, object]:
        with self._lock:
            hits = self.counters["cache_hits_total"]
            misses = self.counters["cache_misses_total"]
            return {
                "counters": dict(self.counters),
                "cache_hit_rate": round(hits / (hits + misses), 4) if (hits + misses) else None,
                "provider_latency_ms": dict(self.provider_latency_ms),
                "measurement_age_seconds": dict(self.measurement_age_seconds),
                "valid_observations": dict(self.valid_observations),
            }

    def render_prometheus(self) -> str:
        snap = self.snapshot()
        lines = []
        for k, v in sorted(snap["counters"].items()):  # type: ignore[union-attr]
            lines.append(f"smc_{k} {v}")
        for prov, lat in sorted(snap["provider_latency_ms"].items()):  # type: ignore[union-attr]
            lines.append(f'smc_provider_latency_ms{{provider="{prov}"}} {lat}')
        for mkey, age in sorted(snap["measurement_age_seconds"].items()):  # type: ignore[union-attr]
            lines.append(f'smc_measurement_age_seconds{{measurement="{mkey}"}} {age}')
        for prod, cnt in sorted(snap["valid_observations"].items()):  # type: ignore[union-attr]
            lines.append(f'smc_valid_observations{{product="{prod}"}} {cnt}')
        return "\n".join(lines) + "\n"
