"""Export a clean static GitHub Pages bundle strictly from published/ (never private/)."""

from __future__ import annotations

import argparse
import json
import os
import shutil
from pathlib import Path
from typing import List

from solar_mission_control.publication.atomic_writer import atomic_write_text
from solar_mission_control.reporting.html_report import render_html_dashboard
from solar_mission_control.reporting.plate_registry import PlateRecord


_ALLOWED_RELEASE_FILES = (
    "snapshot.json",
    "report.txt",
    "report.pdf",
    "interactive_timeline.html",
    "publication_manifest.json",
)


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

    plates: List[PlateRecord] = []
    fig_src = release_dir / "figures"
    if fig_src.is_dir():
        fig_dst = out_root / "figures"
        shutil.copytree(fig_src, fig_dst, dirs_exist_ok=True)
        for img in sorted(fig_dst.glob("*.png")):
            plates.append(
                PlateRecord(
                    key=img.stem,
                    title=img.stem.replace("_", " ").title(),
                    relative_path=f"figures/{img.name}",
                    observation_time_utc=snapshot.get("generated_at"),
                )
            )

    html_doc = render_html_dashboard(
        snapshot,
        plates=plates,
        asset_prefix="./",
        static_mode=True,
        report_download_endpoint=os.environ.get("REPORT_DOWNLOAD_FORM_ENDPOINT"),
        report_download_file=dl_file,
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
