"""Executable v6.1 Operational Reliability Qualification Campaign & Acceptance Report Generator."""

from __future__ import annotations

import argparse
import hashlib
import http.server
import json
import os
import platform
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import tracemalloc
import urllib.error
import urllib.parse
import urllib.request
from contextlib import closing
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = REPO_ROOT / "src"
for _p in (str(REPO_ROOT), str(SRC_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from solar_mission_control.config.loader import load_config  # noqa: E402
from solar_mission_control.core.application import SolarMissionControlApp  # noqa: E402
from solar_mission_control.core.clock import fixed_clock  # noqa: E402
from solar_mission_control.observability.metrics import (  # noqa: E402
    get_database_footprint_bytes,
    get_process_memory_rss_bytes,
)
from solar_mission_control.replay.engine import ReplayEngine  # noqa: E402
from solar_mission_control.replay.scenarios import list_scenarios  # noqa: E402
from solar_mission_control.storage.backup import backup_database, restore_database  # noqa: E402
from solar_mission_control.storage.database import Database  # noqa: E402
from solar_mission_control.storage.migration_runner import MigrationRunner  # noqa: E402
from solar_mission_control.version import RELEASE_NAME, VERSION  # noqa: E402
from tools.export_pages_site import export_pages_site  # noqa: E402


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


class _MockUpstreamState:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.now = datetime(2026, 5, 10, 12, 0, tzinfo=timezone.utc)
        self.regime = "quiet"
        self.kp_val = 2.0
        self.dst_val = -12.0
        self.speed = 420.0
        self.bz = -1.5
        self.xray_long = 8.0e-7
        self.proton_10 = 0.35
        self.webhooks: List[Dict[str, Any]] = []
        self.upstream_hits: int = 0

    def set_regime(self, cycle_idx: int, total_cycles: int, at: datetime) -> str:
        with self.lock:
            self.now = at
            q1 = max(2, total_cycles // 4)
            q2 = max(q1 + 2, total_cycles // 2)
            q3 = max(q2 + 2, (3 * total_cycles) // 4)
            if cycle_idx < q1:
                self.regime = "quiet"
                self.kp_val, self.dst_val, self.speed, self.bz = 2.0, -12.0, 420.0, -1.5
                self.xray_long, self.proton_10 = 8.0e-7, 0.35
            elif cycle_idx < q2:
                self.regime = "elevated"
                self.kp_val, self.dst_val, self.speed, self.bz = 4.3, -38.0, 560.0, -7.5
                self.xray_long, self.proton_10 = 1.4e-5, 2.5
            elif cycle_idx < q3:
                self.regime = "G3_storm"
                self.kp_val, self.dst_val, self.speed, self.bz = 7.3, -145.0, 790.0, -18.5
                self.xray_long, self.proton_10 = 1.2e-4, 42.0
            else:
                self.regime = "recovery"
                self.kp_val, self.dst_val, self.speed, self.bz = 2.7, -22.0, 450.0, -2.0
                self.xray_long, self.proton_10 = 1.1e-6, 0.8
            return self.regime


def _start_mock_upstream_server(state: _MockUpstreamState) -> Tuple[ThreadingHTTPServer, int]:
    class _Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_GET(self) -> None:
            path = urllib.parse.urlparse(self.path).path
            with state.lock:
                state.upstream_hits += 1
                at = state.now
                kp_val = state.kp_val
                dst_val = state.dst_val
                speed = state.speed
                bz = state.bz
                xray_long = state.xray_long
                proton_10 = state.proton_10

            t_obs = (at - timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
            t_kp = (at - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
            t_dst = (at - timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
            t_fc = (at + timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%SZ")
            last_mod = at.strftime("%a, %d %b %Y %H:%M:%S GMT")

            payload: Any = []
            if "xrays" in path:
                payload = [
                    {"time_tag": (at - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ"), "satellite": 18, "energy": "0.1-0.8nm", "flux": xray_long * 0.8},
                    {"time_tag": t_obs, "satellite": 18, "energy": "0.1-0.8nm", "flux": xray_long},
                    {"time_tag": t_obs, "satellite": 18, "energy": "0.05-0.4nm", "flux": xray_long * 0.15},
                ]
            elif "protons" in path:
                payload = [
                    {"time_tag": (at - timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%SZ"), "satellite": 18, "energy": ">=10 MeV", "flux": proton_10 * 0.9},
                    {"time_tag": t_obs, "satellite": 18, "energy": ">=10 MeV", "flux": proton_10},
                    {"time_tag": t_obs, "satellite": 18, "energy": ">=50 MeV", "flux": proton_10 * 0.2},
                    {"time_tag": t_obs, "satellite": 18, "energy": ">=100 MeV", "flux": proton_10 * 0.05},
                ]
            elif "rtsw_wind" in path:
                payload = [
                    {"time_tag": (at - timedelta(minutes=m)).strftime("%Y-%m-%dT%H:%M:%SZ"), "source": "DSCOVR", "proton_speed": speed, "proton_density": 6.5, "proton_temperature": 120000.0, "active": True}
                    for m in range(15, 0, -1)
                ]
            elif "rtsw_mag" in path:
                payload = [
                    {"time_tag": (at - timedelta(minutes=m)).strftime("%Y-%m-%dT%H:%M:%SZ"), "source": "DSCOVR", "bz_gsm": bz, "by_gsm": 2.5, "bt": max(6.0, abs(bz) + 3.0), "active": True}
                    for m in range(15, 0, -1)
                ]
            elif "planetary-k-index-forecast" in path:
                payload = [{"time_tag": t_fc, "kp": kp_val, "observed": "predicted"}]
            elif "planetary-k-index" in path:
                payload = [
                    {"time_tag": (at - timedelta(hours=3 * h)).strftime("%Y-%m-%dT%H:%M:%SZ"), "kp_index": max(1.0, kp_val - 0.3 * h), "observed": "observed"}
                    for h in range(4, 0, -1)
                ] + [{"time_tag": t_kp, "kp_index": kp_val, "observed": "observed"}]
            elif "kyoto-dst" in path:
                payload = [
                    {"time_tag": (at - timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%SZ"), "dst": dst_val}
                    for h in range(6, 0, -1)
                ] + [{"time_tag": t_dst, "dst": dst_val}]
            elif "solar_probabilities" in path:
                payload = [{"date": at.strftime("%Y-%m-%d"), "c_class_1_day": 55, "m_class_1_day": 25 if kp_val >= 4 else 5, "x_class_1_day": 10 if kp_val >= 7 else 1, "protons_1_day": 15 if kp_val >= 7 else 1}]
            elif "solar_regions" in path:
                payload = [{"region": 4100, "observed_date": at.strftime("%Y-%m-%d"), "location": "S15W10", "area": 420, "mag_class": "Beta-Gamma-Delta" if kp_val >= 7 else "Beta", "c_flare_probability": 60, "m_flare_probability": 30, "x_flare_probability": 10}]
            elif "f10-7cm-flux" in path or "f107_cm_flux" in path:
                payload = [{"time_tag": at.strftime("%Y-%m-%dT12:00:00Z"), "flux": 162.5}]
            elif "alerts" in path:
                payload = [{"product_id": "SWPC-TEST-1", "issue_datetime": t_obs, "message": f"SUMMARY: Geomagnetic K-index of {int(round(kp_val))}"}]
            elif path.endswith("/CME"):
                payload = [{
                    "activityID": "2026-05-10T06:00:00-CME-001",
                    "startTime": "2026-05-10T06:00:00Z",
                    "note": "Qualification halo CME",
                    "cmeAnalyses": [{
                        "speed": 920.0,
                        "halfAngle": 45.0,
                        "latitude": -8.0,
                        "longitude": 5.0,
                        "isMostAccurate": True,
                        "enlilList": [{"estimatedShockArrivalTime": (at + timedelta(hours=18)).strftime("%Y-%m-%dT%H:%M:%SZ")}],
                    }],
                }]

            body = json.dumps(payload).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Last-Modified", last_mod)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self) -> None:
            clen = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(clen) if clen > 0 else b"{}"
            with state.lock:
                try:
                    data = json.loads(raw.decode("utf-8"))
                except Exception:
                    data = {"raw": raw.decode("utf-8", errors="replace")}
                state.webhooks.append(data)
            resp = b'{"ok":true}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(resp)))
            self.end_headers()
            self.wfile.write(resp)

        def log_message(self, format: str, *args: object) -> None:
            return

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True, name="mock-upstream-httpd")
    t.start()
    return httpd, int(httpd.server_address[1])


def _rewrite_session_to_local(app: SolarMissionControlApp, mock_port: int) -> None:
    orig_get = app.transport.session.get

    def _local_get(url: str, *args: Any, **kwargs: Any) -> Any:
        parsed = urllib.parse.urlparse(url)
        rewritten = f"http://127.0.0.1:{mock_port}{parsed.path}"
        if parsed.query:
            rewritten = f"{rewritten}?{parsed.query}"
        return orig_get(rewritten, *args, **kwargs)

    app.transport.session.get = _local_get  # type: ignore[method-assign]


def _http_get(url: str, headers: Optional[Dict[str, str]] = None) -> Tuple[int, Dict[str, str], bytes]:
    req = urllib.request.Request(url, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            hdrs = {k.lower(): v for k, v in resp.headers.items()}
            return resp.status, hdrs, resp.read()
    except urllib.error.HTTPError as exc:
        hdrs = {k.lower(): v for k, v in (exc.headers.items() if exc.headers else [])}
        return exc.code, hdrs, exc.read()


def _run_soak_and_budgets(cycles: int, interval_seconds: float, work_root: Path) -> Dict[str, Any]:
    state = _MockUpstreamState()
    mock_httpd, mock_port = _start_mock_upstream_server(state)
    rt = work_root / "soak_rt"
    cfg = load_config(
        cli_overrides={
            "general": {"runtime_dir": str(rt)},
            "publication": {
                "public_artifacts": True,
                "include_plots": True,
                "write_html": True,
                "write_text": True,
                "write_pdf": True,
                "write_interactive_timeline": True,
                "keep_releases": 25,
            },
            "alerting": {
                "enabled": True,
                "webhook_url": f"http://127.0.0.1:{mock_port}/webhook",
                "cooldown_seconds": 0,
            },
            "service": {"host": "127.0.0.1", "port": 0},
        }
    )

    tracemalloc.start()
    app = SolarMissionControlApp(cfg)
    srv = app.create_http_server()
    host, port = srv.start("127.0.0.1", 0)
    base_url = f"http://{host}:{port}"
    baseline_threads = threading.active_count()

    cycle_records: List[Dict[str, Any]] = []
    http_errors: List[str] = []
    soak_run_ids: List[str] = []
    last_sse_id: Optional[str] = "ev-0"
    sse_events_captured = 0

    try:
        _rewrite_session_to_local(app, mock_port)
        start_at = datetime(2026, 5, 10, 12, 0, tzinfo=timezone.utc)
        for idx in range(cycles):
            at = start_at + timedelta(minutes=5 * idx)
            regime = state.set_regime(idx, cycles, at)
            run_id = f"run-soak-{idx + 1:03d}-{regime}"
            soak_run_ids.append(run_id)

            with fixed_clock(at):
                pub, alerts = app.run_cycle(include_science_context=False, dry_run_alerts=False, run_id=run_id)

            pid = pub.publication_id
            endpoints = [
                "/health",
                "/ready",
                "/api/snapshot",
                "/api/telemetry",
                "/api/nowcast",
                "/",
                "/report.txt",
                "/report_snapshot.json",
                "/publication_manifest.json",
                "/metrics",
            ]
            for ep in endpoints:
                st, hdrs, body = _http_get(f"{base_url}{ep}")
                if st != 200:
                    http_errors.append(f"cycle={idx + 1} {ep} -> {st}")
                if ep != "/health" and hdrs.get("x-smc-publication-id") != pid:
                    http_errors.append(f"cycle={idx + 1} {ep} pub_id mismatch: {hdrs.get('x-smc-publication-id')} != {pid}")

            sse_hdrs = {"X-SMC-SSE-Snapshot": "1"}
            if last_sse_id:
                sse_hdrs["Last-Event-ID"] = last_sse_id
            st_sse, hdrs_sse, body_sse = _http_get(f"{base_url}/events", headers=sse_hdrs)
            if st_sse != 200:
                http_errors.append(f"cycle={idx + 1} /events -> {st_sse}")
            sse_txt = body_sse.decode("utf-8", errors="replace")
            for line in sse_txt.splitlines():
                if line.startswith("id: ev-"):
                    last_sse_id = line.split(":", 1)[1].strip()
                    sse_events_captured += 1

            rss_bytes = get_process_memory_rss_bytes() or 0
            rss_mb = round(rss_bytes / (1024.0 * 1024.0), 2)
            cur_tm, peak_tm = tracemalloc.get_traced_memory()
            db_bytes = get_database_footprint_bytes(app.telemetry_db.path)
            cycle_records.append({
                "cycle": idx + 1,
                "regime": regime,
                "run_id": run_id,
                "publication_id": pid,
                "risk_level": pub.snapshot.data["risk"]["level"],
                "risk_score": pub.snapshot.data["risk"]["score"],
                "rss_mb": rss_mb,
                "tracemalloc_mb": round(cur_tm / (1024.0 * 1024.0), 2),
                "tracemalloc_peak_mb": round(peak_tm / (1024.0 * 1024.0), 2),
                "db_kb": round(db_bytes / 1024.0, 2),
                "threads": threading.active_count(),
                "transitions": len(alerts.get("transitions") or []),
            })
            if (idx + 1) % 4 == 0 or idx == 0 or idx + 1 == cycles:
                print(f"      soak cycle {idx + 1}/{cycles} ({regime}, rss={rss_mb} MB)", flush=True)
            if idx + 1 < cycles and interval_seconds > 0:
                time.sleep(interval_seconds)

        metrics_snap = app.metrics.snapshot()
        db_integrity = app.telemetry_db.integrity_check()
        sse_sub_leak = app.event_bus.subscriber_count()
        final_threads = threading.active_count()

        # Backup soak DB before closing
        soak_backup = work_root / "soak_backup.db"
        backup_database(app.telemetry_db, soak_backup)
    finally:
        srv.stop()
        app.close()
        mock_httpd.shutdown()
        mock_httpd.server_close()
        tracemalloc.stop()

    rss_series = [r["rss_mb"] for r in cycle_records]
    rss_steady_ref = rss_series[min(1, len(rss_series) - 1)]
    rss_growth_mb = round(rss_series[-1] - rss_steady_ref, 2)
    peak_rss_mb = round(max(rss_series), 2)
    db_growth_kb = round(cycle_records[-1]["db_kb"] - cycle_records[0]["db_kb"], 2)
    db_kb_per_cycle = round(db_growth_kb / max(1, cycles - 1), 2)
    thread_delta = final_threads - baseline_threads
    job_stats = metrics_snap.get("job_duration_ms") or {}
    api_all = (metrics_snap.get("api_latency_ms") or {}).get("_all") or {}
    core_pipeline_p95 = round(
        float((job_stats.get("acquisition_core") or {}).get("p95_ms") or 0.0)
        + float((job_stats.get("assessment") or {}).get("p95_ms") or 0.0)
        + float((job_stats.get("forecast") or {}).get("p95_ms") or 0.0),
        3,
    )
    full_cycle_p95 = float((job_stats.get("full_cycle") or {}).get("p95_ms") or 0.0)
    api_p95 = float(api_all.get("p95_ms") or 0.0)

    budgets = {
        "peak_rss_mb": {"measured": peak_rss_mb, "budget": "0 < RSS <= 512.0 MB", "passed": 0.0 < peak_rss_mb <= 512.0},
        "steady_state_rss_growth_mb": {"measured": rss_growth_mb, "budget": "<= 96.0 MB", "passed": rss_growth_mb <= 96.0},
        "thread_delta": {"measured": thread_delta, "budget": "<= 2", "passed": thread_delta <= 2},
        "sse_subscriber_leak": {"measured": sse_sub_leak, "budget": "== 0", "passed": sse_sub_leak == 0},
        "sse_events_captured": {"measured": sse_events_captured, "budget": f">= {cycles}", "passed": sse_events_captured >= cycles},
        "db_growth_kb_per_cycle": {"measured": db_kb_per_cycle, "budget": "<= 512.0 KB/cycle", "passed": db_kb_per_cycle <= 512.0},
        "db_integrity_ok": {"measured": db_integrity, "budget": "== True", "passed": bool(db_integrity)},
        "core_pipeline_p95_ms": {"measured": core_pipeline_p95, "budget": "<= 2000.0 ms", "passed": core_pipeline_p95 <= 2000.0},
        "full_cycle_p95_ms": {"measured": full_cycle_p95, "budget": "<= 30000.0 ms", "passed": full_cycle_p95 <= 30000.0},
        "api_get_p95_ms": {"measured": api_p95, "budget": "<= 250.0 ms", "passed": api_p95 <= 250.0},
        "http_errors": {"measured": len(http_errors), "budget": "== 0", "passed": len(http_errors) == 0},
    }

    selected_run_ids = [
        soak_run_ids[0],
        soak_run_ids[len(soak_run_ids) // 2],
        soak_run_ids[-1],
    ]
    return {
        "passed": len(http_errors) == 0 and all(b["passed"] for b in budgets.values()),
        "cycles_completed": len(cycle_records),
        "upstream_http_hits": state.upstream_hits,
        "webhooks_delivered": len(state.webhooks),
        "sse_events_captured": sse_events_captured,
        "http_errors": http_errors,
        "records": cycle_records,
        "budgets": budgets,
        "job_duration_ms": job_stats,
        "api_latency_ms": api_all,
        "soak_db_path": str(rt / "private" / "databases" / "telemetry.db"),
        "soak_backup_path": str(soak_backup),
        "selected_run_ids": selected_run_ids,
    }


def _kill_child_on_marker(script: str, marker_path: Path, env: Dict[str, str], timeout_s: float = 20.0) -> Tuple[int, Optional[int]]:
    proc = subprocess.Popen([sys.executable, "-c", script], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    pid = proc.pid
    try:
        deadline = time.monotonic() + timeout_s
        while not marker_path.is_file() and time.monotonic() < deadline:
            if proc.poll() is not None:
                break
            time.sleep(0.05)
        if not marker_path.is_file():
            out, err = proc.communicate(timeout=3)
            raise RuntimeError(f"Child did not reach kill marker {marker_path}: rc={proc.returncode}\n{out}\n{err}")
        proc.kill()
        rc = proc.wait(timeout=5)
        return pid, rc
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)


def _run_recovery_exercises(work_root: Path) -> Dict[str, Any]:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(SRC_DIR)
    exercises: List[Dict[str, Any]] = []

    # 1. Kill during acquisition
    rt_acq = work_root / "rec_acq"
    marker_acq = work_root / "kill_acq.flag"
    acq_script = f"""
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock
from solar_mission_control.config.loader import load_config
from solar_mission_control.core.application import SolarMissionControlApp
from solar_mission_control.core.clock import fixed_clock

cfg = load_config(cli_overrides={{"general": {{"runtime_dir": r"{rt_acq}"}}, "publication": {{"write_pdf": False, "include_plots": False}}}})
app = SolarMissionControlApp(cfg)
at = datetime(2026, 5, 10, 12, 0, tzinfo=timezone.utc)

def _ok_get(url, params=None, timeout=None):
    r = MagicMock(status_code=200, headers={{"Last-Modified": "Sun, 10 May 2026 11:59:00 GMT", "Content-Type": "application/json"}})
    if "xrays" in url:
        r.json.return_value = [{{"time_tag": "2026-05-10T11:58:00Z", "satellite": 18, "energy": "0.1-0.8nm", "flux": 1.2e-6}}]
    elif "protons" in url:
        r.json.return_value = [{{"time_tag": "2026-05-10T11:58:00Z", "satellite": 18, "energy": ">=10 MeV", "flux": 0.4}}]
    elif "rtsw_wind" in url:
        r.json.return_value = [{{"time_tag": "2026-05-10T11:58:00Z", "source": "DSCOVR", "proton_speed": 430.0, "proton_density": 5.0, "active": True}}]
    elif "rtsw_mag" in url:
        r.json.return_value = [{{"time_tag": "2026-05-10T11:58:00Z", "source": "DSCOVR", "bz_gsm": -2.0, "bt": 5.0, "active": True}}]
    elif "planetary-k-index-forecast" in url:
        r.json.return_value = []
    elif "planetary-k-index" in url:
        r.json.return_value = [{{"time_tag": "2026-05-10T09:00:00Z", "kp_index": 2.3, "observed": "observed"}}]
    elif "kyoto-dst" in url:
        r.json.return_value = [{{"time_tag": "2026-05-10T11:00:00Z", "dst": -15.0}}]
    else:
        r.json.return_value = []
    r.content = b"[]"
    return r

app.transport.session.get = _ok_get
with fixed_clock(at):
    app.run_cycle(include_science_context=False, run_id="run-acq-base")

def _hang_get(url, params=None, timeout=None):
    if "rtsw_wind" in url:
        Path(r"{marker_acq}").write_text("ready", encoding="utf-8")
        time.sleep(30)
    return _ok_get(url, params=params, timeout=timeout)

app.transport.cache = type(app.transport.cache)()
app.transport.session.get = _hang_get
with fixed_clock(at + timedelta(minutes=5)):
    app.run_cycle(include_science_context=False, run_id="run-acq-killed")
"""
    pid1, rc1 = _kill_child_on_marker(acq_script, marker_acq, env)
    cfg1 = load_config(cli_overrides={"general": {"runtime_dir": str(rt_acq)}, "publication": {"write_pdf": False, "include_plots": False}})
    app1 = SolarMissionControlApp(cfg1)
    try:
        db_ok1 = app1.telemetry_db.integrity_check()
        restored_pid1 = app1.published_state.publication_id if app1.published_state else None
        ok1 = bool(db_ok1 and restored_pid1 and "run-acq-base" in restored_pid1)
        exercises.append({
            "name": "kill_during_acquisition",
            "child_pid": pid1,
            "kill_rc": rc1,
            "db_integrity_ok": db_ok1,
            "recovered_publication_id": restored_pid1,
            "passed": ok1,
        })
    finally:
        app1.close()

    # 2. Kill during migration v3
    mig_db_path = work_root / "rec_mig.db"
    marker_mig = work_root / "kill_mig.flag"
    mig_script = f"""
import time
from pathlib import Path
from solar_mission_control.storage.database import Database
from solar_mission_control.storage.migration_runner import MigrationRunner

db = Database(r"{mig_db_path}")
def _pause_v3(version, mig_id):
    if version == 3:
        Path(r"{marker_mig}").write_text("ready", encoding="utf-8")
        time.sleep(30)

MigrationRunner(db).migrate(on_before_commit=_pause_v3)
"""
    pid2, rc2 = _kill_child_on_marker(mig_script, marker_mig, env)
    db2 = Database(mig_db_path)
    runner2 = MigrationRunner(db2)
    pre_ver = runner2.get_schema_version()
    applied2 = runner2.migrate()
    post_ver = runner2.get_schema_version()
    db_ok2 = db2.integrity_check()
    ok2 = bool(pre_ver == 2 and post_ver == 5 and "0003_forecast_issuance" in applied2 and db_ok2)
    exercises.append({
        "name": "kill_during_migration",
        "child_pid": pid2,
        "kill_rc": rc2,
        "pre_restart_schema_version": pre_ver,
        "post_restart_schema_version": post_ver,
        "reapplied_migrations": applied2,
        "db_integrity_ok": db_ok2,
        "passed": ok2,
    })

    # 3. Kill during publication
    rt_pub = work_root / "rec_pub"
    marker_pub = work_root / "kill_pub.flag"
    pub_script = f"""
import time
from pathlib import Path
from solar_mission_control.config.loader import load_config
from solar_mission_control.core.application import SolarMissionControlApp
from solar_mission_control.domain.snapshots import ReportSnapshot

cfg = load_config(cli_overrides={{"general": {{"runtime_dir": r"{rt_pub}"}}, "publication": {{"write_pdf": False, "include_plots": False}}}})
app = SolarMissionControlApp(cfg)
s1 = ReportSnapshot("run-pub-good", "2026-05-10T12:00:00+00:00", {{"risk": {{"score": 15, "level": "NOMINAL", "available": True}}}})
app.snapshot_store.publish(s1, "pub-good", cfg.configuration_hash())

def _hang_stage(stage_dir, reg):
    (stage_dir / "partial.bin").write_text("partial", encoding="utf-8")
    Path(r"{marker_pub}").write_text("ready", encoding="utf-8")
    time.sleep(30)

s2 = ReportSnapshot("run-pub-killed", "2026-05-10T12:05:00+00:00", {{"risk": {{"score": 99, "level": "SEVERE", "available": True}}}})
app.snapshot_store.publish(s2, "pub-killed", cfg.configuration_hash(), artifact_writer=_hang_stage)
"""
    pid3, rc3 = _kill_child_on_marker(pub_script, marker_pub, env)
    cfg3 = load_config(cli_overrides={"general": {"runtime_dir": str(rt_pub)}, "publication": {"write_pdf": False, "include_plots": False}})
    app3 = SolarMissionControlApp(cfg3)
    try:
        restored_pid3 = app3.published_state.publication_id if app3.published_state else None
        killed_release_exists = (rt_pub / "published" / "releases" / "pub-killed").exists()
        ok3 = bool(
            app3.recovered_stale_staging_count >= 1
            and restored_pid3 == "pub-good"
            and not killed_release_exists
            and app3.telemetry_db.integrity_check()
        )
        exercises.append({
            "name": "kill_during_publication",
            "child_pid": pid3,
            "kill_rc": rc3,
            "stale_staging_cleaned": app3.recovered_stale_staging_count,
            "recovered_publication_id": restored_pid3,
            "killed_release_absent": not killed_release_exists,
            "passed": ok3,
        })
    finally:
        app3.close()

    return {"passed": all(e["passed"] for e in exercises), "exercises": exercises}


def _run_backup_restore_qualification(soak_db_path: Path, soak_backup_path: Path, selected_run_ids: List[str], work_root: Path) -> Dict[str, Any]:
    clean_env_dir = work_root / "clean_restore_env"
    clean_env_dir.mkdir(parents=True, exist_ok=True)
    copied_backup = clean_env_dir / "transferred_backup.db"
    shutil.copy2(soak_backup_path, copied_backup)

    restored_db_path = clean_env_dir / "restored_telemetry.db"
    restored_db = restore_database(copied_backup, restored_db_path)
    integrity_ok = restored_db.integrity_check()

    engine = ReplayEngine()
    comparisons: List[Dict[str, Any]] = []
    for rid in selected_run_ids:
        src_res = engine.replay_run_id(soak_db_path, rid)
        rst_res = engine.replay_run_id(restored_db_path, rid)
        comparisons.append({
            "run_id": rid,
            "source_hash": src_res.assessment_hash,
            "restored_hash": rst_res.assessment_hash,
            "identical_hash": src_res.assessment_hash == rst_res.assessment_hash,
            "network_access": rst_res.execution.network_access,
        })

    return {
        "passed": bool(integrity_ok and comparisons and all(c["identical_hash"] and not c["network_access"] for c in comparisons)),
        "backup_sha256": _sha256_file(copied_backup),
        "restored_integrity_ok": integrity_ok,
        "replays": comparisons,
    }


def _run_distribution_parity(work_root: Path) -> Dict[str, Any]:
    bundle = REPO_ROOT / "dist" / "solar_mission_control.py"
    manifest = json.loads((REPO_ROOT / "dist" / "release_manifest.json").read_text(encoding="utf-8"))
    bundle_sha = _sha256_file(bundle)
    if bundle_sha != manifest["bundle_sha256"]:
        raise RuntimeError("dist/solar_mission_control.py SHA-256 mismatch vs release_manifest.json")

    scenarios = list_scenarios(REPO_ROOT / "scenarios")
    pkg_dir = work_root / "parity_pkg"
    std_dir = work_root / "parity_standalone"
    pkg_dir.mkdir(parents=True, exist_ok=True)
    std_dir.mkdir(parents=True, exist_ok=True)
    isolated_bundle = std_dir / "solar_mission_control.py"
    shutil.copy2(bundle, isolated_bundle)

    parity_worker = """
import hashlib, importlib.util, json, pathlib, sys
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

mode = sys.argv[1]
work = pathlib.Path(sys.argv[2])
scenarios = json.loads(sys.argv[3])

if mode == 'standalone':
    spec = importlib.util.spec_from_file_location('smc_standalone', 'solar_mission_control.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

from solar_mission_control.config.loader import load_config
from solar_mission_control.core.application import SolarMissionControlApp
from solar_mission_control.core.clock import fixed_clock
from solar_mission_control.replay.scenarios import run_scenario
from solar_mission_control.reporting.html_report import render_html_dashboard
from solar_mission_control.reporting.text_report import render_text_report
from solar_mission_control.visualization.interactive_series import build_interactive_chart_series

origin = str(pathlib.Path(render_html_dashboard.__code__.co_filename).resolve())

scenario_hashes = {}
for sc in scenarios:
    res = run_scenario(sc)
    scenario_hashes[sc] = res['replay']['assessment_hash']

at = datetime(2026, 5, 10, 12, 0, tzinfo=timezone.utc)
cfg = load_config(cli_overrides={
    'general': {'runtime_dir': str(work / 'rt')},
    'publication': {'write_pdf': False, 'include_plots': False, 'write_interactive_timeline': False, 'public_artifacts': True},
})
app = SolarMissionControlApp(cfg)
try:
    def _fake_get(url, params=None, timeout=None):
        r = MagicMock(status_code=200, headers={'Last-Modified': 'Sun, 10 May 2026 11:59:00 GMT', 'Content-Type': 'application/json'})
        if 'xrays' in url:
            r.json.return_value = [{'time_tag': '2026-05-10T11:58:00Z', 'satellite': 18, 'energy': '0.1-0.8nm', 'flux': 1.2e-6}]
        elif 'protons' in url:
            r.json.return_value = [{'time_tag': '2026-05-10T11:58:00Z', 'satellite': 18, 'energy': '>=10 MeV', 'flux': 0.4}]
        elif 'rtsw_wind' in url:
            r.json.return_value = [{'time_tag': '2026-05-10T11:58:00Z', 'source': 'DSCOVR', 'proton_speed': 430.0, 'proton_density': 5.0, 'active': True}]
        elif 'rtsw_mag' in url:
            r.json.return_value = [{'time_tag': '2026-05-10T11:58:00Z', 'source': 'DSCOVR', 'bz_gsm': -2.0, 'bt': 5.0, 'active': True}]
        elif 'planetary-k-index-forecast' in url:
            r.json.return_value = []
        elif 'planetary-k-index' in url:
            r.json.return_value = [{'time_tag': '2026-05-10T09:00:00Z', 'kp_index': 2.3, 'observed': 'observed'}]
        elif 'kyoto-dst' in url:
            r.json.return_value = [{'time_tag': '2026-05-10T11:00:00Z', 'dst': -15.0}]
        else:
            r.json.return_value = []
        r.content = b'[]'
        return r
    app.transport.session.get = _fake_get
    with fixed_clock(at):
        pub, _ = app.run_cycle(include_science_context=False, run_id='run-parity-fixed')
    txt = render_text_report(pub.snapshot)
    htm = render_html_dashboard(pub.snapshot, publication_id=pub.publication_id)
    series = build_interactive_chart_series(
        xray=app.last_acquired.xray, protons=app.last_acquired.protons, solar_wind=app.last_acquired.solar_wind,
        kp=app.last_acquired.kp, kp_forecasts=[], dst=app.last_acquired.dst, timeline=[],
        f107_rows=[], active_regions=[], events={}, cme_arrivals=[],
        risk=pub.snapshot.data['risk'], risk_cfg=cfg.risk, trend_info={},
    )
    print(json.dumps({
        'origin': origin,
        'scenario_hashes': scenario_hashes,
        'snapshot_content_hash': pub.snapshot.content_hash,
        'report_txt_sha256': hashlib.sha256(txt.encode('utf-8')).hexdigest(),
        'index_html_sha256': hashlib.sha256(htm.encode('utf-8')).hexdigest(),
        'series_sha256': hashlib.sha256(json.dumps(series, sort_keys=True).encode('utf-8')).hexdigest(),
    }))
finally:
    app.close()
"""

    env_pkg = dict(os.environ)
    env_pkg["PYTHONPATH"] = str(SRC_DIR)
    p_pkg = subprocess.run(
        [sys.executable, "-c", parity_worker, "package", str(pkg_dir), json.dumps(scenarios)],
        cwd=str(REPO_ROOT),
        env=env_pkg,
        capture_output=True,
        text=True,
        check=False,
    )
    if p_pkg.returncode != 0:
        raise RuntimeError(f"Package parity worker failed:\n{p_pkg.stderr}\n{p_pkg.stdout}")

    env_std = dict(os.environ)
    env_std.pop("PYTHONPATH", None)
    p_std = subprocess.run(
        [sys.executable, "-c", parity_worker, "standalone", str(std_dir), json.dumps(scenarios)],
        cwd=str(std_dir),
        env=env_std,
        capture_output=True,
        text=True,
        check=False,
    )
    if p_std.returncode != 0:
        raise RuntimeError(f"Standalone parity worker failed:\n{p_std.stderr}\n{p_std.stdout}")

    res_pkg = json.loads(p_pkg.stdout.strip().splitlines()[-1])
    res_std = json.loads(p_std.stdout.strip().splitlines()[-1])

    isolated_ok = "smc_standalone_" in res_std["origin"] and str(SRC_DIR).lower() not in res_std["origin"].lower()
    scenario_rows = []
    for sc in scenarios:
        h_pkg = res_pkg["scenario_hashes"][sc]
        h_std = res_std["scenario_hashes"][sc]
        scenario_rows.append({"scenario": sc, "package_hash": h_pkg, "standalone_hash": h_std, "equal": h_pkg == h_std})

    render_keys = ("snapshot_content_hash", "report_txt_sha256", "index_html_sha256", "series_sha256")
    render_rows = [
        {"artifact": k, "package_hash": res_pkg[k], "standalone_hash": res_std[k], "equal": res_pkg[k] == res_std[k]}
        for k in render_keys
    ]

    return {
        "passed": bool(isolated_ok and all(r["equal"] for r in scenario_rows) and all(r["equal"] for r in render_rows)),
        "bundle_sha256": bundle_sha,
        "standalone_isolated_import_ok": isolated_ok,
        "standalone_origin": res_std["origin"],
        "scenario_parity": scenario_rows,
        "render_parity": render_rows,
    }


def _run_publication_consistency(work_root: Path) -> Dict[str, Any]:
    rt = work_root / "pub_cons_rt"
    state = _MockUpstreamState()
    mock_httpd, mock_port = _start_mock_upstream_server(state)
    cfg = load_config(
        cli_overrides={
            "general": {"runtime_dir": str(rt)},
            "publication": {"public_artifacts": True, "include_plots": False, "write_pdf": True, "write_text": True, "write_html": True},
            "service": {"host": "127.0.0.1", "port": 0},
        }
    )
    app = SolarMissionControlApp(cfg)
    srv = app.create_http_server()
    host, port = srv.start("127.0.0.1", 0)
    base_url = f"http://{host}:{port}"
    rows: List[Dict[str, Any]] = []
    try:
        _rewrite_session_to_local(app, mock_port)
        start_at = datetime(2026, 5, 10, 12, 0, tzinfo=timezone.utc)
        prev_sse_id: Optional[str] = "ev-0"
        for idx, (kp_v, sp, bz_v) in enumerate(((2.0, 420.0, -1.5), (6.5, 720.0, -16.0), (2.5, 440.0, -2.0)), 1):
            at = start_at + timedelta(minutes=10 * idx)
            with state.lock:
                state.now = at
                state.kp_val, state.speed, state.bz = kp_v, sp, bz_v
            with fixed_clock(at):
                pub, _ = app.run_cycle(include_science_context=False, run_id=f"run-pcons-{idx}")
            pid = pub.publication_id

            api_ok = True
            for ep in ("/api/snapshot", "/api/telemetry", "/api/nowcast", "/ready"):
                st, hdrs, body = _http_get(f"{base_url}{ep}")
                data = json.loads(body.decode("utf-8"))
                if st != 200 or hdrs.get("x-smc-publication-id") != pid or data.get("publication_id") != pid:
                    api_ok = False

            st_h, hdrs_h, body_h = _http_get(f"{base_url}/")
            html_doc = body_h.decode("utf-8")
            dash_ok = (
                st_h == 200
                and hdrs_h.get("x-smc-publication-id") == pid
                and f'meta name="smc-publication-id" content="{pid}"' in html_doc
                and f'data-publication-id="{pid}"' in html_doc
            )

            dl_ok = True
            for dl in ("/report_snapshot.json", "/report.txt", "/report.pdf", "/publication_manifest.json"):
                st_d, hdrs_d, _ = _http_get(f"{base_url}{dl}")
                if st_d != 200 or hdrs_d.get("x-smc-publication-id") != pid:
                    dl_ok = False

            sse_hdrs = {"X-SMC-SSE-Snapshot": "1"}
            if prev_sse_id:
                sse_hdrs["Last-Event-ID"] = prev_sse_id
            st_s, hdrs_s, body_s = _http_get(f"{base_url}/events", headers=sse_hdrs)
            sse_txt = body_s.decode("utf-8")
            sse_ok = st_s == 200 and hdrs_s.get("x-smc-publication-id") == pid and (
                True if prev_sse_id is None else (f'"publication_id": "{pid}"' in sse_txt)
            )
            for line in sse_txt.splitlines():
                if line.startswith("id: ev-"):
                    prev_sse_id = line.split(":", 1)[1].strip()

            site_dir = export_pages_site(rt / "published", work_root / f"site_{idx}")
            dash_json = json.loads((site_dir / "data" / "dashboard.json").read_text(encoding="utf-8"))
            site_man = json.loads((site_dir / "publication_manifest.json").read_text(encoding="utf-8"))
            site_html = (site_dir / "index.html").read_text(encoding="utf-8")
            pages_ok = (
                dash_json.get("publication_id") == pid
                and site_man.get("publication_id") == pid
                and f'data-publication-id="{pid}"' in site_html
            )
            rows.append({
                "publication_id": pid,
                "api_ok": api_ok,
                "dashboard_ok": dash_ok,
                "downloads_ok": dl_ok,
                "sse_ok": sse_ok,
                "pages_export_ok": pages_ok,
                "passed": api_ok and dash_ok and dl_ok and sse_ok and pages_ok,
            })
    finally:
        srv.stop()
        app.close()
        mock_httpd.shutdown()
        mock_httpd.server_close()

    return {"passed": all(r["passed"] for r in rows), "publications": rows}


def _render_markdown(report: Dict[str, Any]) -> str:
    soak = report["soak"]
    budgets = soak["budgets"]
    rec = report["recovery"]
    bkp = report["backup_restore"]
    par = report["distribution_parity"]
    cons = report["publication_consistency"]

    lines = [
        f"# Solar Mission Control {VERSION} ({RELEASE_NAME}) — Operational Acceptance Report",
        "",
        f"- **Generated (UTC):** `{report['generated_at']}`",
        f"- **Platform:** `{report['environment']['platform']}` | **Python:** `{report['environment']['python']}`",
        f"- **Standalone Bundle SHA-256:** `{par['bundle_sha256'][:16]}...`",
        f"- **Overall Qualification Verdict:** **{'PASS' if report['overall_passed'] else 'FAIL'}**",
        "",
        "---",
        "",
        "## Executive Qualification Scorecard",
        "",
        "| Deliverable | Gate | Status | Key Measured Evidence |",
        "|---|---|---|---|",
        f"| 1. Soak-Test Campaign | {soak['cycles_completed']} cycles (acquisition, publication, alerts, plots/HTML/PDF) | **{'PASS' if soak['passed'] else 'FAIL'}** | {soak['cycles_completed']} cycles, {soak['webhooks_delivered']} webhooks, {soak['sse_events_captured']} SSE events, {len(soak['http_errors'])} HTTP errors |",
        f"| 2. Resource Budgets | Memory, threads, DB growth, job p95, API p95 | **{'PASS' if all(b['passed'] for b in budgets.values()) else 'FAIL'}** | Peak RSS {budgets['peak_rss_mb']['measured']} MB, Thread delta {budgets['thread_delta']['measured']}, DB {budgets['db_growth_kb_per_cycle']['measured']} KB/cycle, API p95 {budgets['api_get_p95_ms']['measured']} ms |",
        f"| 3. Recovery Exercises | Real OS `proc.kill()` during acquisition, migration, publication | **{'PASS' if rec['passed'] else 'FAIL'}** | {sum(1 for e in rec['exercises'] if e['passed'])}/{len(rec['exercises'])} exercises passed |",
        f"| 4. Backup / Restore Qualification | Clean-environment restore & deterministic run replay | **{'PASS' if bkp['passed'] else 'FAIL'}** | {sum(1 for r in bkp['replays'] if r['identical_hash'])}/{len(bkp['replays'])} archived runs reproduced bit-for-bit (`network_access=False`) |",
        f"| 5. Distribution Parity | Modular `src/` package vs. standalone `dist/solar_mission_control.py` | **{'PASS' if par['passed'] else 'FAIL'}** | {sum(1 for r in par['scenario_parity'] if r['equal'])}/{len(par['scenario_parity'])} scenarios + {sum(1 for r in par['render_parity'] if r['equal'])}/{len(par['render_parity'])} render hashes identical |",
        f"| 6. Publication Consistency | API, dashboard, downloads, SSE, Pages export | **{'PASS' if cons['passed'] else 'FAIL'}** | {sum(1 for p in cons['publications'] if p['passed'])}/{len(cons['publications'])} sequential releases 100% aligned |",
        "",
        "---",
        "",
        "## 1. Soak-Test Campaign & Resource Budgets",
        "",
        "| Budget Metric | Measured | Threshold | Status |",
        "|---|---|---|---|",
    ]
    for k, b in budgets.items():
        lines.append(f"| `{k}` | `{b['measured']}` | `{b['budget']}` | **{'PASS' if b['passed'] else 'FAIL'}** |")

    lines.extend([
        "",
        "### Stage Job Durations (ms)",
        "",
        "| Stage | Count | p50 (ms) | p95 (ms) | Max (ms) |",
        "|---|---|---|---|---|",
    ])
    for job, st in sorted((soak.get("job_duration_ms") or {}).items()):
        lines.append(f"| `{job}` | {st['count']} | {st['p50_ms']} | {st['p95_ms']} | {st['max_ms']} |")

    lines.extend([
        "",
        "---",
        "",
        "## 2. Recovery Exercises (Real OS Subprocess `SIGKILL`/`TerminateProcess`)",
        "",
        "| Exercise | Child PID | Exit Code | Integrity / Recovery Verification | Status |",
        "|---|---|---|---|---|",
    ])
    for ex in rec["exercises"]:
        detail = ", ".join(f"{k}={v}" for k, v in ex.items() if k not in {"name", "child_pid", "kill_rc", "passed"})
        lines.append(f"| `{ex['name']}` | `{ex['child_pid']}` | `{ex['kill_rc']}` | `{detail}` | **{'PASS' if ex['passed'] else 'FAIL'}** |")

    lines.extend([
        "",
        "---",
        "",
        "## 3. Backup / Restore Qualification",
        "",
        f"- **Transferred Backup SHA-256:** `{bkp['backup_sha256']}`",
        f"- **Restored `PRAGMA integrity_check`:** `{bkp['restored_integrity_ok']}`",
        "",
        "| Run ID | Source Replay Hash | Restored Replay Hash | Identical | Network Access |",
        "|---|---|---|---|---|",
    ])
    for r in bkp["replays"]:
        lines.append(f"| `{r['run_id']}` | `{r['source_hash'][:16]}...` | `{r['restored_hash'][:16]}...` | `{r['identical_hash']}` | `{r['network_access']}` |")

    lines.extend([
        "",
        "---",
        "",
        "## 4. Distribution Parity (`src/` Package vs. Standalone Bundle)",
        "",
        f"- **Standalone Isolated Import Verified:** `{par['standalone_isolated_import_ok']}` (`{par['standalone_origin']}`)",
        "",
        "| Check | Package Hash | Standalone Hash | Equal |",
        "|---|---|---|---|",
    ])
    for r in par["scenario_parity"]:
        lines.append(f"| Scenario `{r['scenario']}` | `{r['package_hash'][:16]}...` | `{r['standalone_hash'][:16]}...` | **{'PASS' if r['equal'] else 'FAIL'}** |")
    for r in par["render_parity"]:
        lines.append(f"| Render `{r['artifact']}` | `{r['package_hash'][:16]}...` | `{r['standalone_hash'][:16]}...` | **{'PASS' if r['equal'] else 'FAIL'}** |")

    lines.extend([
        "",
        "---",
        "",
        "## 5. Publication Consistency Matrix",
        "",
        "| Publication ID | API | Dashboard | Downloads | SSE | Pages Export | Status |",
        "|---|---|---|---|---|---|---|",
    ])
    for p in cons["publications"]:
        lines.append(
            f"| `{p['publication_id']}` | `{p['api_ok']}` | `{p['dashboard_ok']}` | `{p['downloads_ok']}` | `{p['sse_ok']}` | `{p['pages_export_ok']}` | **{'PASS' if p['passed'] else 'FAIL'}** |"
        )

    lines.extend([
        "",
        "---",
        "",
        "## Scope & Operational Notes",
        "",
        "- Upstream NOAA SWPC, NASA DONKI, and alert webhook endpoints during the soak campaign were served over real local loopback HTTP sockets (`127.0.0.1`) so socket transport, caching, raw payload archiving, SQLite WAL persistence, alerting, plotting, PDF/HTML/text rendering, and live HTTP/SSE serving ran end-to-end without external internet flakiness.",
        "- All 3 crash-recovery exercises used real OS child process termination (`Popen.kill()`), followed by cold-start recovery on the persisted runtime/database directory.",
    ])
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Solar Mission Control v6.1 Operational Reliability Qualification")
    parser.add_argument("--cycles", type=int, default=16)
    parser.add_argument("--interval-seconds", type=float, default=0.2)
    parser.add_argument("--out-md", default="docs/operational_acceptance_v6_1.md")
    parser.add_argument("--out-json", default="docs/operational_acceptance_v6_1.json")
    args = parser.parse_args()

    with tempfile.TemporaryDirectory(prefix="smc_v61_qual_", ignore_cleanup_errors=True) as td:
        work_root = Path(td)
        print("[1/5] Running soak-test campaign & resource budgets...", flush=True)
        soak = _run_soak_and_budgets(args.cycles, args.interval_seconds, work_root)
        failed_b = {k: v for k, v in soak['budgets'].items() if not v['passed']}
        print(f"      Soak complete: {soak['cycles_completed']} cycles, passed={soak['passed']}, failed_budgets={failed_b}, http_errors={soak['http_errors'][:3]}", flush=True)
        print("[2/5] Running OS subprocess kill-recovery exercises...", flush=True)
        recovery = _run_recovery_exercises(work_root)
        print(f"      Recovery complete: passed={recovery['passed']}", flush=True)
        print("[3/5] Running backup/restore replay qualification...", flush=True)
        backup_restore = _run_backup_restore_qualification(
            Path(soak["soak_db_path"]),
            Path(soak["soak_backup_path"]),
            list(soak["selected_run_ids"]),
            work_root,
        )
        print(f"      Backup/restore complete: passed={backup_restore['passed']}", flush=True)
        print("[4/5] Running src vs standalone distribution parity...", flush=True)
        parity = _run_distribution_parity(work_root)
        print(f"      Parity complete: passed={parity['passed']}", flush=True)
        print("[5/5] Running cross-surface publication consistency...", flush=True)
        consistency = _run_publication_consistency(work_root)
        print(f"      Consistency complete: passed={consistency['passed']}", flush=True)

    overall_passed = bool(
        soak["passed"]
        and recovery["passed"]
        and backup_restore["passed"]
        and parity["passed"]
        and consistency["passed"]
    )
    report = {
        "version": VERSION,
        "release_name": RELEASE_NAME,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "environment": {"platform": platform.platform(), "python": platform.python_version()},
        "overall_passed": overall_passed,
        "soak": soak,
        "recovery": recovery,
        "backup_restore": backup_restore,
        "distribution_parity": parity,
        "publication_consistency": consistency,
    }

    md_path = REPO_ROOT / args.out_md
    json_path = REPO_ROOT / args.out_json
    md_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text(_render_markdown(report), encoding="utf-8")
    json_path.write_text(json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8")
    print(json.dumps({"overall_passed": overall_passed, "out_md": str(md_path), "out_json": str(json_path)}, indent=2))
    return 0 if overall_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
