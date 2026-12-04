"""CLI `serve` command."""

from __future__ import annotations

import argparse
import logging
import threading
import time

from solar_mission_control.config.models import AppConfig
from solar_mission_control.core.application import SolarMissionControlApp
from solar_mission_control.version import VERSION

logger = logging.getLogger(__name__)


def _worker_loop(
    app: SolarMissionControlApp,
    srv: object,
    stop_event: threading.Event,
    *,
    core_interval: float,
    science_interval: float,
) -> None:
    """Periodically update PublishedState in the background (GET routes stay read-only)."""
    last_science = -float(science_interval)
    while not stop_event.is_set():
        now_mono = time.monotonic()
        include_sci = (now_mono - last_science) >= float(science_interval)
        try:
            pub, _ = app.run_cycle(include_science_context=include_sci)
            srv.deps.published_state = pub  # type: ignore[attr-defined]
            if include_sci:
                last_science = time.monotonic()
        except Exception as exc:
            logger.warning("Background serve worker cycle failed: %s", exc)
        if stop_event.wait(timeout=max(5.0, float(core_interval))):
            break


def run_serve(args: argparse.Namespace, config: AppConfig) -> int:
    app = SolarMissionControlApp(config)
    srv = app.create_http_server()
    stop_event = threading.Event()
    worker_thread: threading.Thread | None = None
    try:
        host, port = srv.start(host=args.host, port=args.port)
        print(f"Solar Mission Control {VERSION} listening on http://{host}:{port}", flush=True)
        if getattr(args, "with_worker", False):
            core_int = float(getattr(args, "interval", config.acquisition.core_interval_seconds))
            sci_int = float(getattr(args, "science_interval", config.acquisition.science_interval_seconds))
            worker_thread = threading.Thread(
                target=_worker_loop,
                args=(app, srv, stop_event),
                kwargs={"core_interval": core_int, "science_interval": sci_int},
                daemon=True,
                name="smc-serve-worker",
            )
            worker_thread.start()
        try:
            while True:
                time.sleep(1.0)
        except KeyboardInterrupt:
            return 0
    finally:
        stop_event.set()
        if worker_thread is not None:
            worker_thread.join(timeout=2.0)
        srv.stop()
        app.close()
