"""Operational observability metrics registry with Prometheus exposition."""

from __future__ import annotations

import os
import sys
from collections import deque
from pathlib import Path
from threading import Lock
from typing import Deque, Dict, List, Optional


def get_process_memory_rss_bytes() -> Optional[int]:
    """Return current process resident set size (RSS) in bytes across Windows and POSIX."""
    if sys.platform.startswith("win"):
        try:
            import ctypes
            from ctypes import wintypes

            class _PROCESS_MEMORY_COUNTERS(ctypes.Structure):
                _fields_ = [
                    ("cb", wintypes.DWORD),
                    ("PageFaultCount", wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t),
                ]

            pmc = _PROCESS_MEMORY_COUNTERS()
            pmc.cb = ctypes.sizeof(_PROCESS_MEMORY_COUNTERS)
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.GetCurrentProcess.restype = wintypes.HANDLE
            k32.K32GetProcessMemoryInfo.argtypes = [
                wintypes.HANDLE,
                ctypes.POINTER(_PROCESS_MEMORY_COUNTERS),
                wintypes.DWORD,
            ]
            k32.K32GetProcessMemoryInfo.restype = wintypes.BOOL
            if k32.K32GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb):
                return int(pmc.WorkingSetSize)
        except Exception:
            return None
        return None
    statm = Path("/proc/self/statm")
    if statm.is_file():
        try:
            parts = statm.read_text(encoding="utf-8").split()
            if len(parts) >= 2:
                return int(parts[1]) * os.sysconf("SC_PAGE_SIZE")
        except Exception:
            pass
    try:
        import resource

        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return int(rss * 1024) if rss > 0 else None
    except Exception:
        return None


def get_database_footprint_bytes(db_path: str | Path) -> int:
    """Return total byte footprint of SQLite main DB plus WAL and SHM sidecar files."""
    p = Path(db_path)
    total = 0
    for candidate in (p, Path(f"{p}-wal"), Path(f"{p}-shm")):
        try:
            if candidate.is_file():
                total += int(candidate.stat().st_size)
        except OSError:
            continue
    return total


def _percentiles(samples: List[float]) -> Dict[str, Optional[float]]:
    if not samples:
        return {"count": 0, "last_ms": None, "p50_ms": None, "p95_ms": None, "max_ms": None}
    ordered = sorted(samples)
    n = len(ordered)
    p50 = ordered[int(round(0.50 * (n - 1)))]
    p95 = ordered[int(round(0.95 * (n - 1)))]
    return {
        "count": n,
        "last_ms": round(samples[-1], 3),
        "p50_ms": round(p50, 3),
        "p95_ms": round(p95, 3),
        "max_ms": round(ordered[-1], 3),
    }


class MetricsRegistry:
    """Tracks operational counters & gauges (latency, cache hits, schema errors, L1 switches, resources)."""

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
        self._job_durations_ms: Dict[str, Deque[float]] = {}
        self._api_latencies_ms: Dict[str, Deque[float]] = {}
        self._resources: Dict[str, Optional[int]] = {
            "memory_rss_bytes": None,
            "active_workers": None,
            "database_size_bytes": None,
        }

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

    def observe_job_duration(self, job: str, duration_ms: float) -> None:
        with self._lock:
            buf = self._job_durations_ms.setdefault(job, deque(maxlen=512))
            buf.append(max(0.0, float(duration_ms)))

    def observe_api_latency(self, route: str, duration_ms: float) -> None:
        val = max(0.0, float(duration_ms))
        with self._lock:
            self._api_latencies_ms.setdefault(route, deque(maxlen=1024)).append(val)
            self._api_latencies_ms.setdefault("_all", deque(maxlen=1024)).append(val)

    def update_resource_gauges(
        self,
        *,
        memory_rss_bytes: Optional[int] = None,
        active_workers: Optional[int] = None,
        database_size_bytes: Optional[int] = None,
    ) -> None:
        with self._lock:
            if memory_rss_bytes is not None:
                self._resources["memory_rss_bytes"] = int(memory_rss_bytes)
            if active_workers is not None:
                self._resources["active_workers"] = int(active_workers)
            if database_size_bytes is not None:
                self._resources["database_size_bytes"] = int(database_size_bytes)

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
                "job_duration_ms": {k: _percentiles(list(v)) for k, v in self._job_durations_ms.items()},
                "api_latency_ms": {k: _percentiles(list(v)) for k, v in self._api_latencies_ms.items()},
                "resources": dict(self._resources),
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
        for job, stats in sorted(snap["job_duration_ms"].items()):  # type: ignore[union-attr]
            if stats["last_ms"] is not None:
                lines.append(f'smc_job_duration_ms{{job="{job}"}} {stats["last_ms"]}')
            if stats["p95_ms"] is not None:
                lines.append(f'smc_job_duration_p95_ms{{job="{job}"}} {stats["p95_ms"]}')
        for route, stats in sorted(snap["api_latency_ms"].items()):  # type: ignore[union-attr]
            if stats["p95_ms"] is not None:
                lines.append(f'smc_api_latency_ms{{route="{route}",stat="p95"}} {stats["p95_ms"]}')
            if stats["max_ms"] is not None:
                lines.append(f'smc_api_latency_ms{{route="{route}",stat="max"}} {stats["max_ms"]}')
        res = snap["resources"]  # type: ignore[assignment]
        if res.get("memory_rss_bytes") is not None:
            lines.append(f"smc_process_memory_rss_bytes {res['memory_rss_bytes']}")
        if res.get("active_workers") is not None:
            lines.append(f"smc_active_workers {res['active_workers']}")
        if res.get("database_size_bytes") is not None:
            lines.append(f"smc_database_size_bytes {res['database_size_bytes']}")
        return "\n".join(lines) + "\n"
