"""Export a clean static GitHub Pages bundle strictly from published/ (never private/)."""

from __future__ import annotations

import argparse
import json
import os
import shutil
from pathlib import Path
from typing import List

from solar_mission_control.publication.atomic_writer import atomic_write_json, atomic_write_text
from solar_mission_control.publication.serialization import json_safe_value
from solar_mission_control.reporting.html_report import render_html_dashboard
from solar_mission_control.reporting.plate_registry import PlateRecord


_ALLOWED_RELEASE_FILES = (
    "snapshot.json",
    "report.txt",
    "report.pdf",
    "interactive_timeline.html",
    "publication_manifest.json",
    "plates_manifest.json",
    "unavailable_plates.json",
)
_SAFE_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}


def _load_release_plates(release_dir: Path, out_root: Path, snapshot: dict) -> List[PlateRecord]:
    manifest_path = release_dir / "plates_manifest.json"
    plates: List[PlateRecord] = []
    if manifest_path.is_file():
        try:
            raw_items = json.loads(manifest_path.read_text(encoding="utf-8"))
            if isinstance(raw_items, list):
                for item in raw_items:
                    if not isinstance(item, dict):
                        continue
                    rel = str(item.get("relative_path") or "").lstrip("./")
                    if not rel or not (out_root / rel).is_file():
                        continue
                    plates.append(
                        PlateRecord(
                            key=str(item.get("key") or Path(rel).stem),
                            title=str(item.get("title") or Path(rel).stem),
                            relative_path=rel,
                            observation_time_utc=item.get("observation_time_utc") or snapshot.get("generated_at"),
                            context_only=bool(item.get("context_only", False)),
                            category=str(item.get("category") or ("figure" if rel.startswith("figures/") else "imagery")),
                            caption=str(item.get("caption") or ""),
                            source=str(item.get("source") or ""),
                            plate_number=item.get("plate_number"),
                            section=str(item.get("section") or ("figures" if rel.startswith("figures/") else "imagery")),
                            source_dimensions=item.get("source_dimensions"),
                            final_dimensions=item.get("final_dimensions"),
                            science_fill_percent=item.get("science_fill_percent"),
                        )
                    )
                if plates:
                    return plates
        except (OSError, ValueError):
            plates = []

    fig_dst = out_root / "figures"
    if fig_dst.is_dir():
        for img in sorted(fig_dst.glob("*.png")):
            plates.append(
                PlateRecord(
                    key=img.stem,
                    title=img.stem.replace("_", " ").title(),
                    relative_path=f"figures/{img.name}",
                    observation_time_utc=snapshot.get("generated_at"),
                    category="figure",
                )
            )
    img_dst = out_root / "images"
    if img_dst.is_dir():
        for img in sorted(img_dst.iterdir()):
            if img.is_file() and img.suffix.lower() in _SAFE_IMAGE_EXTENSIONS:
                plates.append(
                    PlateRecord(
                        key=img.stem,
                        title=img.stem.replace("_", " ").title(),
                        relative_path=f"images/{img.name}",
                        observation_time_utc=snapshot.get("generated_at"),
                        context_only=True,
                        category="imagery",
                    )
                )
    return plates


def export_pages_site(published_dir: str | Path, out_dir: str | Path) -> Path:
    """Copy active release artifacts + static shell into ``out_dir`` with subpath-safe ``./`` links."""
    pub_root = Path(published_dir).resolve()
    current_path = pub_root / "current.json"
    if not current_path.is_file():
        raise FileNotFoundError(f"Published pointer missing: {current_path}")

    pointer = json.loads(current_path.read_text(encoding="utf-8"))
    release_rel = pointer.get("release_dir")
    if not release_rel:
        raise ValueError("current.json missing release_dir")
    release_dir = (pub_root / release_rel).resolve()
    release_dir.relative_to(pub_root)  # ensure no traversal out of published_dir
    if not release_dir.is_dir():
        raise FileNotFoundError(f"Active release directory missing: {release_dir}")

    snapshot_path = release_dir / "snapshot.json"
    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))

    out_root = Path(out_dir)
    if out_root.exists():
        shutil.rmtree(out_root)
    out_root.mkdir(parents=True, exist_ok=True)

    src_static = pub_root / "static"
    if src_static.is_dir():
        shutil.copytree(src_static, out_root / "static", dirs_exist_ok=True)

    for fname in _ALLOWED_RELEASE_FILES:
        src_file = release_dir / fname
        if src_file.is_file():
            shutil.copy2(src_file, out_root / fname)

    # Backward-compatible filenames expected by online publishing checks
    if (out_root / "snapshot.json").is_file():
        shutil.copy2(out_root / "snapshot.json", out_root / "report_snapshot.json")
    dl_file = os.environ.get("REPORT_DOWNLOAD_FILE", "solar_mission_control_report.pdf").strip() or "solar_mission_control_report.pdf"
    if (out_root / "report.pdf").is_file() and dl_file != "report.pdf":
        shutil.copy2(out_root / "report.pdf", out_root / dl_file)

    fig_src = release_dir / "figures"
    if fig_src.is_dir():
        shutil.copytree(fig_src, out_root / "figures", dirs_exist_ok=True)

    img_src = release_dir / "images"
    if img_src.is_dir():
        img_dst = out_root / "images"
        img_dst.mkdir(parents=True, exist_ok=True)
        for img_file in sorted(img_src.iterdir()):
            if img_file.is_file() and img_file.suffix.lower() in _SAFE_IMAGE_EXTENSIONS:
                shutil.copy2(img_file, img_dst / img_file.name)

    plates = _load_release_plates(release_dir, out_root, snapshot)
    unavailable_plates = []
    unavail_src = release_dir / "unavailable_plates.json"
    if unavail_src.is_file():
        try:
            loaded_u = json.loads(unavail_src.read_text(encoding="utf-8"))
            if isinstance(loaded_u, list):
                unavailable_plates = loaded_u
        except (OSError, ValueError):
            unavailable_plates = []

    data_dir = out_root / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    conds = snapshot.get("conditions") or {}
    raw_diag = snapshot.get("diagnostics") or {}
    extra = raw_diag.get("conditions_extra") or {}
    evs = snapshot.get("events") or {}
    dashboard_data = json_safe_value({
        "schema_version": snapshot.get("schema_version", "6.0"),
        "publication_id": pointer.get("publication_id"),
        "generated_at": snapshot.get("generated_at"),
        "run_id": snapshot.get("run_id"),
        "risk": snapshot.get("risk"),
        "conditions": conds,
        "forecast_outlook": snapshot.get("forecast_outlook"),
        "l1_validation": snapshot.get("l1_validation"),
        "nowcast": snapshot.get("nowcast"),
        "diagnostics": {
            k: v for k, v in raw_diag.items()
            if k not in ("conditions_extra", "chart_series")
        },
        "live_summary": {
            "r_scale": extra.get("r_scale"),
            "s_scale": extra.get("s_scale"),
            "g_scale": extra.get("g_scale"),
            "xray_class": extra.get("xray_class"),
            "active_alerts_count": (extra.get("swpc_alerts") or {}).get("active_count", 0),
            "flare_count": len(evs.get("flares") or []),
            "cme_count": len(evs.get("cmes") or []),
        },
        "data_quality": snapshot.get("data_quality"),
    })
    atomic_write_json(data_dir / "dashboard.json", dashboard_data)

    history_path = data_dir / "history.json"
    sw_c = conds.get("solar_wind") or {}
    gm_c = conds.get("geomagnetic") or {}
    risk_c = snapshot.get("risk") or {}
    history_entry = json_safe_value({
        "timestamp": snapshot.get("generated_at"),
        "risk": risk_c.get("score"),
        "level": risk_c.get("level"),
        "kp": gm_c.get("kp"),
        "dst": gm_c.get("dst"),
        "wind_speed": sw_c.get("speed"),
        "bz": sw_c.get("bz"),
    })
    atomic_write_json(history_path, [history_entry])

    html_doc = render_html_dashboard(
        snapshot,
        plates=plates,
        asset_prefix="./",
        static_mode=True,
        report_download_endpoint=os.environ.get("REPORT_DOWNLOAD_FORM_ENDPOINT"),
        report_download_file=dl_file,
        unavailable_plates=unavailable_plates,
        publication_id=pointer.get("publication_id"),
    )
    atomic_write_text(out_root / "index.html", html_doc)
    atomic_write_text(out_root / ".nojekyll", "")
    return out_root


def main() -> int:
    parser = argparse.ArgumentParser(description="Export published Solar Mission Control release for GitHub Pages")
    parser.add_argument("--published", default="smc-runtime/published", help="Path to smc-runtime/published")
    parser.add_argument("--out", default="_site", help="Output static site directory")
    args = parser.parse_args()
    out = export_pages_site(args.published, args.out)
    print(f"Exported static GitHub Pages bundle to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
