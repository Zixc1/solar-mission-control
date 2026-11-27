"""Atomic publication cycle producing consistent snapshot, reports, plots, alerts, and SSE events."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any, Dict, Optional

from solar_mission_control.alerting.dispatcher import AlertDispatcher
from solar_mission_control.config.models import AppConfig
from solar_mission_control.core.clock import utcnow
from solar_mission_control.domain.forecasts import ForecastIssuance
from solar_mission_control.domain.snapshots import PublishedState
from solar_mission_control.orchestration.acquisition_cycle import AcquiredTelemetry
from solar_mission_control.orchestration.assessment_cycle import AssessmentOutput
from solar_mission_control.publication.artifact_registry import ArtifactRegistry
from solar_mission_control.publication.atomic_writer import atomic_write_text
from solar_mission_control.publication.snapshot_builder import build_report_snapshot
from solar_mission_control.publication.snapshot_store import SnapshotStore
from solar_mission_control.reporting.html_report import render_html_dashboard
from solar_mission_control.reporting.pdf_report import write_pdf_report
from solar_mission_control.reporting.plate_registry import PlateRecord, PlateRegistry
from solar_mission_control.reporting.text_report import render_text_report
from solar_mission_control.storage.run_repository import RunRepository
from solar_mission_control.streaming.event_bus import EventBus
from solar_mission_control.streaming.state_changes import detect_state_changes
from solar_mission_control.visualization.interactive_timeline import write_interactive_timeline
from solar_mission_control.visualization.plots import (
    plot_geomagnetic,
    plot_protons,
    plot_risk_timeline,
    plot_solar_wind,
    plot_xray,
)


def _sync_static_assets(published_dir: Path) -> None:
    src_static = Path(__file__).resolve().parent.parent / "assets" / "static"
    dst_static = published_dir / "static"
    if src_static.is_dir():
        shutil.copytree(src_static, dst_static, dirs_exist_ok=True)


class PublicationCycle:
    """Publishes one complete run atomically and dispatches alert incidents & SSE updates."""

    def __init__(
        self,
        config: AppConfig,
        snapshot_store: SnapshotStore,
        run_repo: Optional[RunRepository] = None,
        alert_dispatcher: Optional[AlertDispatcher] = None,
        event_bus: Optional[EventBus] = None,
    ) -> None:
        self.config = config
        self.snapshot_store = snapshot_store
        self.run_repo = run_repo
        self.alert_dispatcher = alert_dispatcher
        self.event_bus = event_bus

    def publish(
        self,
        *,
        run_id: str,
        acquired: AcquiredTelemetry,
        assessed: AssessmentOutput,
        nowcast: Optional[ForecastIssuance],
        previous_state: Optional[PublishedState] = None,
        dry_run_alerts: bool = False,
    ) -> tuple[PublishedState, Dict[str, Any]]:
        now = utcnow()
        pub_id = f"pub-{now.strftime('%Y%m%dT%H%M%SZ')}-{run_id}"
        snapshot = build_report_snapshot(
            run_id=run_id,
            config=self.config,
            measurements=assessed.measurements,
            quality=assessed.quality,
            risk=assessed.risk,
            outlook=assessed.outlook,
            nowcast=nowcast,
            l1_validation=assessed.l1_validation,
            l1_consensus=assessed.l1_consensus,
            events=acquired.events,
            diagnostics=assessed.diagnostics,
            timeline=assessed.timeline,
            despike_edits=assessed.despike_edits,
            science_context=acquired.science_context,
            generated_at=now.isoformat(),
        )

        alert_outcome: Dict[str, Any] = {"active_incidents": [], "transitions": [], "dispatches": []}
        if self.alert_dispatcher is not None:
            alert_outcome = self.alert_dispatcher.process_snapshot(snapshot, dry_run=dry_run_alerts)

        incidents_objs = self.alert_dispatcher.incident_manager.repo.list_incidents(active_only=True) if self.alert_dispatcher else []
        _sync_static_assets(self.snapshot_store.published_dir)

        def _write_artifacts(stage_dir: Path, reg: ArtifactRegistry) -> None:
            plates = PlateRegistry()
            if self.config.publication.include_plots:
                fig_dir = stage_dir / "figures"
                for key, title, path in (
                    ("xray", "GOES X-Ray Flux", plot_xray(acquired.xray, fig_dir / "xray_flux.png")),
                    ("protons", "GOES Proton Flux", plot_protons(acquired.protons, fig_dir / "proton_flux.png")),
                    ("solar_wind", "L1 Solar Wind", plot_solar_wind(assessed.cleaned_solar_wind, fig_dir / "solar_wind.png")),
                    ("geomagnetic", "Geomagnetic Indices", plot_geomagnetic(acquired.kp, acquired.dst, fig_dir / "geomagnetic.png")),
                    ("risk_timeline", "Operational Risk Timeline", plot_risk_timeline(assessed.timeline, fig_dir / "risk_timeline.png")),
                ):
                    if path is not None and path.is_file():
                        reg.register_file(f"figure_{key}", path)
                        plates.add(
                            PlateRecord(
                                key=key,
                                title=title,
                                relative_path=f"/releases/{pub_id}/figures/{path.name}",
                                observation_time_utc=snapshot.generated_at,
                            )
                        )

            if self.config.publication.write_text:
                txt_path = stage_dir / "report.txt"
                atomic_write_text(txt_path, render_text_report(snapshot))
                reg.register_file("report_txt", txt_path)

            if self.config.publication.write_html:
                html_path = stage_dir / "index.html"
                atomic_write_text(
                    html_path,
                    render_html_dashboard(snapshot, plates=plates.all(), incidents=incidents_objs),
                )
                reg.register_file("index_html", html_path)

            if self.config.publication.write_pdf:
                pdf_path = write_pdf_report(snapshot, stage_dir / "report.pdf")
                if pdf_path is not None and pdf_path.is_file():
                    reg.register_file("report_pdf", pdf_path)

            if self.config.publication.write_interactive_timeline:
                tl_path = write_interactive_timeline(assessed.timeline, stage_dir / "interactive_timeline.html")
                if tl_path.is_file():
                    reg.register_file("interactive_timeline", tl_path)

        published = self.snapshot_store.publish(
            snapshot=snapshot,
            publication_id=pub_id,
            configuration_hash=self.config.configuration_hash(),
            artifact_writer=_write_artifacts,
        )

        if self.run_repo is not None:
            self.run_repo.save_publication_manifest(published.manifest)
            self.run_repo.save_run(
                run_id,
                started_at=snapshot.generated_at,
                completed_at=published.published_at,
                status="COMPLETED",
                configuration_hash=self.config.configuration_hash(),
                input_manifest={"measurements": {k: m.observation_time for k, m in assessed.measurements.items()}},
                configuration_redacted=self.config.to_dict(redacted=True),
                assessment_hash=snapshot.content_hash,
                assessment=snapshot.to_dict(),
                forecasts=nowcast.to_dict() if nowcast else None,
                publication_id=published.publication_id,
                publication_manifest=published.manifest.to_dict(),
            )

        if self.event_bus is not None:
            for ev_type, ev_data in detect_state_changes(previous_state, published):
                self.event_bus.publish(ev_type, ev_data)

        return published, alert_outcome
