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
from solar_mission_control.publication.atomic_writer import atomic_write_json, atomic_write_text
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
    plot_active_regions,
    plot_auroral_boundary,
    plot_cme_arrival_windows,
    plot_cme_speed_vs_transit,
    plot_cmes,
    plot_f107,
    plot_geomagnetic,
    plot_overview,
    plot_protons,
    plot_risk_timeline,
    plot_risk_trend,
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
            manifest_plates: list[PlateRecord] = []
            unavailable_items: list[Dict[str, Any]] = list(assessed.diagnostics.get("unavailable_plates") or [])
            plate_num = 0

            if self.config.publication.include_plots:
                fig_dir = stage_dir / "figures"
                cme_arrivals = assessed.diagnostics.get("cme_arrivals") or []
                trend_info = assessed.diagnostics.get("risk_trend_24h") or {}
                f107_rows = acquired.f107_cycle or acquired.f107

                figure_specs = (
                    ("risk_timeline", "forecast", "Historical & Forecast Risk Timeline", "Solid lines are reconstructed history; dashed lines reflect forecast Kp & flare probabilities (gaps preserved).", plot_risk_timeline(assessed.timeline, fig_dir / "risk_timeline.png")),
                    ("risk_trend", "forecast", "24-Hour Operational Risk Trend", "Rolling 24h composite and component risk trends with robust slope indicator.", plot_risk_trend(assessed.timeline, trend_info, fig_dir / "risk_trend.png")),
                    ("geomagnetic", "forecast", "Geomagnetic Activity: Observed & Forecast Kp + Dst", "Bar color shows NOAA G-scale; hatched bars are forecast; lower panel tracks Kyoto Dst storm thresholds.", plot_geomagnetic(acquired.kp, acquired.dst, fig_dir / "geomagnetic.png", kp_forecasts=acquired.kp_forecasts)),
                    ("auroral_boundary", "forecast", "Estimated Equatorward Auroral Boundary", "Kp-derived empirical screening boundary; use OVATION imagery for operational auroral probability.", plot_auroral_boundary(acquired.kp, acquired.kp_forecasts, fig_dir / "auroral_boundary.png")),
                    ("solar_wind", "solar-wind", "L1 Solar Wind Stack & Newell Coupling", "Speed, proton density, log proton temperature, IMF Bt/Bz (southward fill), and Newell coupling.", plot_solar_wind(assessed.cleaned_solar_wind, fig_dir / "solar_wind.png")),
                    ("xray", "events", "GOES Soft X-Ray Flux", "Primary 0.1-0.8 nm and 0.05-0.4 nm GOES channels over shaded A-X flare bands.", plot_xray(acquired.xray, fig_dir / "xray_flux.png")),
                    ("protons", "events", "GOES Integral Proton Flux", "GOES >=10, >=50, and >=100 MeV integral proton flux against NOAA S1-S5 thresholds.", plot_protons(acquired.protons, fig_dir / "proton_flux.png")),
                    ("active_regions", "events", "NOAA Active-Region Flare Probabilities", "Latest NOAA numbered active-region 24h C / M / X flare probabilities (area fallback when absent).", plot_active_regions(acquired.active_regions, fig_dir / "active_regions.png")),
                    ("cmes", "events", "DONKI CME Kinematics", "CME plane-of-sky speed vs launch time scaled by half-angle, highlighting Earth-directed events and ETAs.", plot_cmes(acquired.events.get("cmes") or [], fig_dir / "cme_population.png", cme_arrivals=cme_arrivals)),
                    ("cme_arrival_windows", "events", "Earth-Directed CME Arrival Windows", "Dedicated launch and Earth-arrival screening bands with configurable +/- uncertainty.", plot_cme_arrival_windows(cme_arrivals, fig_dir / "cme_arrival_windows.png")),
                    ("cme_speed_transit", "events", "CME Speed vs Modeled Transit Time", "Modeled screening transit time versus POS speed (with linear fit when >=3 events).", plot_cme_speed_vs_transit(cme_arrivals, fig_dir / "cme_speed_transit.png")),
                    ("f107", "events", "F10.7 cm Solar-Cycle Radio Flux", "Monthly/daily F10.7 cm radio flux [sfu] with centered 13-month smooth.", plot_f107(f107_rows, fig_dir / "f107_flux.png")),
                    ("overview", "events", "Flare Tally & Weighted Risk Breakdown", "72h flare counts by class alongside component risk bars, obs-only total, and blended risk score.", plot_overview(assessed.risk, acquired.events, self.config.risk, fig_dir / "overview.png")),
                )
                for key, sec, title, caption, path in figure_specs:
                    if path is not None and path.is_file():
                        plate_num += 1
                        reg.register_file(f"figure_{key}", path)
                        plates.add(
                            PlateRecord(
                                key=key,
                                title=title,
                                relative_path=f"/releases/{pub_id}/figures/{path.name}",
                                observation_time_utc=snapshot.generated_at,
                                category="figure",
                                caption=caption,
                                plate_number=plate_num,
                                section=sec,
                            )
                        )
                        manifest_plates.append(
                            PlateRecord(
                                key=key,
                                title=title,
                                relative_path=f"figures/{path.name}",
                                observation_time_utc=snapshot.generated_at,
                                category="figure",
                                caption=caption,
                                plate_number=plate_num,
                                section=sec,
                            )
                        )
                    elif key in ("cme_arrival_windows", "cme_speed_transit"):
                        unavailable_items.append({
                            "key": key,
                            "title": title,
                            "reason": "No Earth-directed CME with a usable arrival estimate in this window.",
                        })

            if self.config.publication.include_images and acquired.imagery_plates:
                img_dir = stage_dir / "images"
                img_dir.mkdir(parents=True, exist_ok=True)
                for item in acquired.imagery_plates:
                    src_img = Path(str(item.get("staged_path") or ""))
                    if not src_img.is_file() or src_img.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp", ".gif"}:
                        continue
                    plate_num += 1
                    dst_img = img_dir / src_img.name
                    shutil.copy2(src_img, dst_img)
                    reg.register_file(f"image_{item['key']}", dst_img)
                    common_kw = {
                        "key": str(item["key"]),
                        "title": str(item["title"]),
                        "observation_time_utc": item.get("observation_time_utc"),
                        "context_only": True,
                        "category": str(item.get("category") or "imagery"),
                        "caption": str(item.get("caption") or ""),
                        "source": str(item.get("source") or ""),
                        "plate_number": plate_num,
                        "section": "imagery",
                        "source_dimensions": item.get("source_dimensions"),
                        "final_dimensions": item.get("final_dimensions"),
                        "science_fill_percent": item.get("science_fill_percent"),
                    }
                    plates.add(PlateRecord(relative_path=f"/releases/{pub_id}/images/{dst_img.name}", **common_kw))
                    manifest_plates.append(PlateRecord(relative_path=f"images/{dst_img.name}", **common_kw))

            plates_manifest_path = stage_dir / "plates_manifest.json"
            atomic_write_json(plates_manifest_path, [p.to_dict() for p in manifest_plates])
            reg.register_file("plates_manifest", plates_manifest_path)

            if unavailable_items:
                unavail_path = stage_dir / "unavailable_plates.json"
                atomic_write_json(unavail_path, unavailable_items)
                reg.register_file("unavailable_plates", unavail_path)

            if self.config.publication.write_text:
                txt_path = stage_dir / "report.txt"
                atomic_write_text(txt_path, render_text_report(snapshot, plates=manifest_plates))
                reg.register_file("report_txt", txt_path)

            if self.config.publication.write_html:
                html_path = stage_dir / "index.html"
                atomic_write_text(
                    html_path,
                    render_html_dashboard(
                        snapshot,
                        plates=plates.all(),
                        incidents=incidents_objs,
                        unavailable_plates=unavailable_items,
                        publication_id=pub_id,
                    ),
                )
                reg.register_file("index_html", html_path)

            if self.config.publication.write_pdf:
                pdf_path = write_pdf_report(snapshot, stage_dir / "report.pdf", plates=manifest_plates, base_dir=stage_dir)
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
