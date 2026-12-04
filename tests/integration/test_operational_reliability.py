import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock

from tests import conftest  # noqa: F401
from solar_mission_control.config.loader import load_config
from solar_mission_control.core.application import SolarMissionControlApp
from solar_mission_control.core.clock import fixed_clock
from solar_mission_control.domain.snapshots import ReportSnapshot
from solar_mission_control.domain.telemetry import (
    DstObservation,
    KpObservation,
    ProtonData,
    SolarWindData,
    XRayData,
)
from solar_mission_control.replay.engine import ReplayEngine
from solar_mission_control.storage.backup import backup_database, restore_database
from solar_mission_control.storage.database import Database
from solar_mission_control.storage.migration_runner import MigrationRunner
from solar_mission_control.storage.run_repository import RunRepository
from solar_mission_control.storage.telemetry_repository import TelemetryRepository
from solar_mission_control.streaming.sse import iter_sse_chunks
from tools.export_pages_site import export_pages_site


def _wire_mock_feeds(app: SolarMissionControlApp, at: datetime, *, kp_val: float = 2.3, speed: float = 430.0, bz: float = -2.0) -> None:
    t_str = (at - timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
    kp_str = (at - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    dst_str = (at - timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M:%SZ")

    def _fake_get(url, params=None, timeout=None):
        r = MagicMock(
            status_code=200,
            headers={"Last-Modified": "Sun, 10 May 2026 11:59:00 GMT", "Content-Type": "application/json"},
        )
        if "xrays" in url:
            r.json.return_value = [{"time_tag": t_str, "satellite": 18, "energy": "0.1-0.8nm", "flux": 1.2e-6}]
        elif "protons" in url:
            r.json.return_value = [{"time_tag": t_str, "satellite": 18, "energy": ">=10 MeV", "flux": 0.4}]
        elif "rtsw_wind" in url:
            r.json.return_value = [{"time_tag": t_str, "source": "DSCOVR", "proton_speed": speed, "proton_density": 5.0, "active": True}]
        elif "rtsw_mag" in url:
            r.json.return_value = [{"time_tag": t_str, "source": "DSCOVR", "bz_gsm": bz, "bt": max(5.0, abs(bz) + 2.0), "active": True}]
        elif "planetary-k-index-forecast" in url:
            r.json.return_value = []
        elif "planetary-k-index" in url:
            r.json.return_value = [{"time_tag": kp_str, "kp_index": kp_val, "observed": "observed"}]
        elif "kyoto-dst" in url:
            r.json.return_value = [{"time_tag": dst_str, "dst": -15.0}]
        else:
            r.json.return_value = []
        r.content = b"[]"
        return r

    app.transport.session.get = _fake_get  # type: ignore[method-assign]


class TestOperationalReliability(unittest.TestCase):
    def test_startup_recovers_last_published_state_and_cleans_stale_staging(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            rt = Path(td) / "rt"
            at = datetime(2026, 5, 10, 12, 0, tzinfo=timezone.utc)
            cfg = load_config(
                cli_overrides={
                    "general": {"runtime_dir": str(rt)},
                    "publication": {"write_pdf": False, "include_plots": False, "public_artifacts": True},
                }
            )
            app1 = SolarMissionControlApp(cfg)
            try:
                _wire_mock_feeds(app1, at)
                with fixed_clock(at):
                    pub1, _ = app1.run_cycle(include_science_context=False, run_id="run-rec-1")
            finally:
                app1.close()

            orphan = rt / "private" / "staging" / "pub-crashed-mid-stage"
            orphan.mkdir(parents=True, exist_ok=True)
            (orphan / "partial.tmp").write_text("incomplete", encoding="utf-8")

            app2 = SolarMissionControlApp(cfg)
            try:
                self.assertEqual(app2.recovered_stale_staging_count, 1)
                self.assertFalse(orphan.exists())
                self.assertIsNotNone(app2.published_state)
                self.assertEqual(app2.published_state.publication_id, pub1.publication_id)
                self.assertEqual(app2.published_state.snapshot.content_hash, pub1.snapshot.content_hash)

                router = app2.create_http_server().router
                r_ready = router.dispatch("GET", "/ready", {})
                r_snap = router.dispatch("GET", "/api/snapshot", {})
                self.assertEqual(r_ready.status, 200)
                self.assertEqual(r_snap.status, 200)
                self.assertEqual(r_ready.headers.get("X-SMC-Publication-ID"), pub1.publication_id)
                self.assertEqual(json.loads(r_snap.body)["publication_id"], pub1.publication_id)
            finally:
                app2.close()

    def test_transactional_migration_rollback_and_idempotent_recovery(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            db = Database(Path(td) / "mig_recover.db")
            runner = MigrationRunner(db)

            def _crash_on_v2(version: int, mig_id: str) -> None:
                if version == 2:
                    raise RuntimeError("simulated power loss before commit on v2")

            with self.assertRaises(RuntimeError):
                runner.migrate(on_before_commit=_crash_on_v2)

            # v1 committed, v2 rolled back cleanly with zero partial v2 tables
            self.assertEqual(runner.get_schema_version(), 1)
            with db.connect(readonly=True) as conn:
                v2_tbl = conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='ts_observation_versions'"
                ).fetchone()
            self.assertIsNone(v2_tbl)

            # Restarting migration completes cleanly to v5 and passes integrity_check
            applied = runner.migrate()
            self.assertIn("0002_observation_provenance", applied)
            self.assertEqual(runner.get_schema_version(), 5)
            self.assertTrue(db.integrity_check())

    def test_publication_id_consistency_across_api_dashboard_downloads_sse_and_pages(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            rt = Path(td) / "rt"
            at = datetime(2026, 5, 10, 12, 0, tzinfo=timezone.utc)
            cfg = load_config(
                cli_overrides={
                    "general": {"runtime_dir": str(rt)},
                    "publication": {"write_pdf": False, "include_plots": False, "public_artifacts": True},
                    "service": {"host": "127.0.0.1", "port": 0},
                }
            )
            app = SolarMissionControlApp(cfg)
            srv = app.create_http_server()
            host, port = srv.start("127.0.0.1", 0)
            try:
                _wire_mock_feeds(app, at, kp_val=2.0, speed=420.0, bz=-1.5)
                with fixed_clock(at):
                    pub1, _ = app.run_cycle(include_science_context=False, run_id="run-cons-1")

                _wire_mock_feeds(app, at + timedelta(minutes=5), kp_val=6.7, speed=720.0, bz=-16.0)
                with fixed_clock(at + timedelta(minutes=5)):
                    pub2, _ = app.run_cycle(include_science_context=False, run_id="run-cons-2")

                pid = pub2.publication_id
                self.assertNotEqual(pub1.publication_id, pid)

                base = f"http://{host}:{port}"
                for path in ("/api/snapshot", "/api/telemetry", "/api/nowcast", "/ready"):
                    with urllib.request.urlopen(f"{base}{path}", timeout=5) as resp:
                        self.assertEqual(resp.status, 200)
                        self.assertEqual(resp.headers.get("X-SMC-Publication-ID"), pid)
                        payload = json.loads(resp.read().decode("utf-8"))
                        self.assertEqual(payload.get("publication_id"), pid)

                with urllib.request.urlopen(f"{base}/", timeout=5) as resp:
                    self.assertEqual(resp.headers.get("X-SMC-Publication-ID"), pid)
                    html_doc = resp.read().decode("utf-8")
                    self.assertIn(f'meta name="smc-publication-id" content="{pid}"', html_doc)
                    self.assertIn(f'data-publication-id="{pid}"', html_doc)

                for dl_path in ("/report_snapshot.json", "/report.txt", "/publication_manifest.json"):
                    with urllib.request.urlopen(f"{base}{dl_path}", timeout=5) as resp:
                        self.assertEqual(resp.status, 200)
                        self.assertEqual(resp.headers.get("X-SMC-Publication-ID"), pid)

                sse_raw = b"".join(
                    iter_sse_chunks(app.event_bus, last_event_id="ev-1", snapshot_only=True)
                ).decode("utf-8")
                self.assertIn(f'"publication_id": "{pid}"', sse_raw)
                self.assertIn("event: snapshot_published", sse_raw)
                self.assertIn("event: risk_changed", sse_raw)

                req_sse = urllib.request.Request(
                    f"{base}/events",
                    headers={"X-SMC-SSE-Snapshot": "1", "Last-Event-ID": "ev-1"},
                )
                with urllib.request.urlopen(req_sse, timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    self.assertEqual(resp.headers.get("X-SMC-Publication-ID"), pid)
                    sse_http = resp.read().decode("utf-8")
                    self.assertIn(f'"publication_id": "{pid}"', sse_http)

                site_dir = export_pages_site(rt / "published", Path(td) / "_site")
                dash_json = json.loads((site_dir / "data" / "dashboard.json").read_text(encoding="utf-8"))
                site_html = (site_dir / "index.html").read_text(encoding="utf-8")
                site_man = json.loads((site_dir / "publication_manifest.json").read_text(encoding="utf-8"))
                self.assertEqual(dash_json.get("publication_id"), pid)
                self.assertEqual(site_man.get("publication_id"), pid)
                self.assertIn(f'data-publication-id="{pid}"', site_html)
            finally:
                srv.stop()
                app.close()

    def test_resource_budget_and_latency_metrics_exposed_in_prometheus(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            rt = Path(td) / "rt"
            at = datetime(2026, 5, 10, 12, 0, tzinfo=timezone.utc)
            cfg = load_config(
                cli_overrides={
                    "general": {"runtime_dir": str(rt)},
                    "publication": {"write_pdf": False, "include_plots": False},
                }
            )
            app = SolarMissionControlApp(cfg)
            try:
                _wire_mock_feeds(app, at)
                with fixed_clock(at):
                    app.run_cycle(include_science_context=False, run_id="run-metrics-1")
                router = app.create_http_server().router
                _ = router.dispatch("GET", "/api/snapshot", {})
                metrics_resp = router.dispatch("GET", "/metrics", {})
                self.assertEqual(metrics_resp.status, 200)
                prom = metrics_resp.body.decode("utf-8")
                self.assertIn('smc_job_duration_ms{job="full_cycle"}', prom)
                self.assertIn('smc_api_latency_ms{route="/api/snapshot",stat="p95"}', prom)
                self.assertIn("smc_active_workers ", prom)
                self.assertIn("smc_database_size_bytes ", prom)
                self.assertIn("smc_process_memory_rss_bytes ", prom)
                from solar_mission_control.observability.metrics import get_process_memory_rss_bytes
                self.assertGreater(get_process_memory_rss_bytes() or 0, 0)
            finally:
                app.close()

    def test_backup_restore_reproduces_selected_archived_runs_in_clean_environment(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            src_dir = Path(td) / "source"
            clean_dir = Path(td) / "clean_env"
            src_db_path = src_dir / "telemetry.db"
            db = Database(src_db_path)
            MigrationRunner(db).migrate()
            tel = TelemetryRepository(db)
            runs = RunRepository(db)

            t1 = datetime(2026, 5, 10, 12, 0, tzinfo=timezone.utc)
            t2 = datetime(2026, 5, 10, 15, 0, tzinfo=timezone.utc)
            for t, kp_v, dst_v, sp in ((t1, 2.0, -10.0, 410.0), (t2, 6.0, -90.0, 680.0)):
                tel.save_xray([XRayData(t - timedelta(minutes=2), 1e-7, 1e-6, retrieved_at=t.isoformat())])
                tel.save_protons([ProtonData(t - timedelta(minutes=2), 0.4, 0.1, 0.05, retrieved_at=t.isoformat())])
                tel.save_solar_wind([
                    SolarWindData(t - timedelta(minutes=m), sp, 5.0, 1e5, -4.0, 6.0, source="DSCOVR", active=True, retrieved_at=t.isoformat())
                    for m in range(1, 90)
                ])
                tel.save_kp([KpObservation(t - timedelta(hours=1), kp_v, retrieved_at=t.isoformat())])
                tel.save_dst([DstObservation(t - timedelta(hours=1), dst_v, retrieved_at=t.isoformat())])

            runs.save_run("run-quiet", started_at=t1.isoformat(), completed_at=t1.isoformat(), status="COMPLETED", configuration_hash="c", input_manifest={}, configuration_redacted={})
            runs.save_run("run-storm", started_at=t2.isoformat(), completed_at=t2.isoformat(), status="COMPLETED", configuration_hash="c", input_manifest={}, configuration_redacted={})

            backup_file = backup_database(db, src_dir / "backup.db")
            restored_db_path = clean_dir / "restored.db"
            restore_database(backup_file, restored_db_path)

            eng = ReplayEngine()
            for rid in ("run-quiet", "run-storm"):
                orig = eng.replay_run_id(src_db_path, rid)
                rest = eng.replay_run_id(restored_db_path, rid)
                self.assertEqual(orig.assessment_hash, rest.assessment_hash)
                self.assertFalse(rest.execution.network_access)

    def test_real_subprocess_kill_during_publication_recovers_cleanly(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            rt = Path(td) / "rt"
            marker = Path(td) / "ready_to_kill.flag"
            child_script = f"""
import time
from pathlib import Path
from solar_mission_control.config.loader import load_config
from solar_mission_control.core.application import SolarMissionControlApp
from solar_mission_control.domain.snapshots import ReportSnapshot

cfg = load_config(cli_overrides={{"general": {{"runtime_dir": r"{rt}"}}, "publication": {{"write_pdf": False, "include_plots": False}}}})
app = SolarMissionControlApp(cfg)
s1 = ReportSnapshot("run-good", "2026-05-10T12:00:00+00:00", {{"risk": {{"score": 12, "level": "NOMINAL", "available": True}}}})
app.snapshot_store.publish(s1, "pub-good", cfg.configuration_hash())

def _hang_mid_stage(stage_dir, reg):
    (stage_dir / "partial.txt").write_text("unfinished", encoding="utf-8")
    Path(r"{marker}").write_text("ready", encoding="utf-8")
    time.sleep(30)

s2 = ReportSnapshot("run-killed", "2026-05-10T12:05:00+00:00", {{"risk": {{"score": 99, "level": "SEVERE", "available": True}}}})
app.snapshot_store.publish(s2, "pub-killed", cfg.configuration_hash(), artifact_writer=_hang_mid_stage)
"""
            env = dict(os.environ)
            env["PYTHONPATH"] = str(conftest.SRC_DIR)
            proc = subprocess.Popen([sys.executable, "-c", child_script], env=env)
            try:
                deadline = time.monotonic() + 15.0
                while not marker.is_file() and time.monotonic() < deadline:
                    if proc.poll() is not None:
                        break
                    time.sleep(0.05)
                self.assertTrue(marker.is_file(), "Child process did not reach mid-stage marker")
                proc.kill()
                proc.wait(timeout=5)
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=5)

            cfg = load_config(cli_overrides={"general": {"runtime_dir": str(rt)}, "publication": {"write_pdf": False, "include_plots": False}})
            restarted = SolarMissionControlApp(cfg)
            try:
                self.assertGreaterEqual(restarted.recovered_stale_staging_count, 1)
                self.assertIsNotNone(restarted.published_state)
                self.assertEqual(restarted.published_state.publication_id, "pub-good")
                self.assertFalse((rt / "published" / "releases" / "pub-killed").exists())

                s3 = ReportSnapshot("run-after", "2026-05-10T12:10:00+00:00", {"risk": {"score": 18, "level": "NOMINAL", "available": True}})
                pub3 = restarted.snapshot_store.publish(s3, "pub-after", cfg.configuration_hash())
                self.assertEqual(pub3.publication_id, "pub-after")
            finally:
                restarted.close()
