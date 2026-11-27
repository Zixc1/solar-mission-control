"""Side-by-side 72h flare tally and weighted risk breakdown overview plot (v5.8)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from solar_mission_control.config.models import RiskConfig
from solar_mission_control.domain.assessments import RiskAssessment
from solar_mission_control.processing.finite_numbers import is_finite_number
from solar_mission_control.visualization.figure_writer import save_figure
from solar_mission_control.visualization.styles import HAS_MATPLOTLIB, PALETTE, SCALE_COLORS, plt, style_axis


def _risk_color(score: Optional[float]) -> str:
    if score is None or not is_finite_number(score):
        return PALETTE["muted"]
    s = float(score)
    if s >= 80.0:
        return SCALE_COLORS[5]
    if s >= 60.0:
        return SCALE_COLORS[4]
    if s >= 40.0:
        return SCALE_COLORS[3]
    if s >= 20.0:
        return SCALE_COLORS[1]
    return SCALE_COLORS[0]


def plot_overview(
    risk: RiskAssessment | Dict[str, Any],
    events: Dict[str, Any],
    risk_cfg: RiskConfig,
    dest_path: Path,
) -> Optional[Path]:
    if not HAS_MATPLOTLIB or plt is None:
        return None
    r_dict = risk.to_dict() if isinstance(risk, RiskAssessment) else dict(risk)
    comp = r_dict.get("component_assessments") or {}

    fig, (ax0, ax1) = plt.subplots(1, 2, figsize=(9.8, 4.2), dpi=135, gridspec_kw={"wspace": 0.42})
    fig.patch.set_facecolor(PALETTE["bg"])
    style_axis(ax0)
    style_axis(ax1)

    # Left: 72h flare tally by class A..X
    counts = {"A": 0, "B": 0, "C": 0, "M": 0, "X": 0}
    for f in events.get("flares") or []:
        if not isinstance(f, dict):
            continue
        cls = str(f.get("class_type") or "").strip().upper()
        if cls and cls[0] in counts:
            counts[cls[0]] += 1
    classes = ["A", "B", "C", "M", "X"]
    vals = [counts[c] for c in classes]
    sev = [0, 0, 1, 3, 5]
    ax0.bar(classes, vals, color=[SCALE_COLORS[s] for s in sev], width=0.6)
    for idx, v in enumerate(vals):
        ax0.text(idx, v, str(v), ha="center", va="bottom", fontsize=9, color=PALETTE["text"])
    ax0.set_ylim(0, max(vals + [1]) * 1.25)
    ax0.set_ylabel("Flares in window", color=PALETTE["text"], fontsize=8)
    ax0.set_title("Flare Tally by Class", color=PALETTE["text"], fontsize=10, weight="bold")
    ax0.grid(axis="x", visible=False)

    # Right: weighted risk breakdown bars
    rows = (
        ("X-ray", (comp.get("xray") or {}).get("score"), risk_cfg.xray_weight),
        ("Protons", (comp.get("protons") or {}).get("score"), risk_cfg.proton_weight),
        ("Geomagnetic", (comp.get("kp") or {}).get("score"), risk_cfg.geomagnetic_weight),
        ("Solar wind", (comp.get("solar_wind") or {}).get("score"), risk_cfg.solar_wind_weight),
    )
    labels = [f"{n} x{w:.2f}" for n, _, w in rows]
    scores = [s for _, s, _ in rows]
    bar_vals = [float(s) if is_finite_number(s) else 0.0 for s in scores]
    pos = list(range(len(rows)))
    ax1.barh(pos, bar_vals, color=[_risk_color(s) for s in scores], height=0.58)
    ax1.set_yticks(pos)
    ax1.set_yticklabels(labels)
    ax1.invert_yaxis()
    ax1.set_xlim(0, 114)
    ax1.set_xlabel("Component Risk [0-100]", color=PALETTE["text"], fontsize=8)

    overall_val = r_dict.get("score")
    obs_val = r_dict.get("observations_only_score")
    fc_val = r_dict.get("forecast_component_score")
    if is_finite_number(obs_val):
        ax1.axvline(float(obs_val), color=PALETTE["muted"], lw=1.0, ls=":")
    if is_finite_number(overall_val):
        ax1.axvline(float(overall_val), color=PALETTE["text"], lw=1.3, ls="--")
    for p, sc, bv in zip(pos, scores, bar_vals):
        txt = f"{float(sc):.0f}" if is_finite_number(sc) else "N/A"
        ax1.text(bv + 2.0, p, txt, va="center", fontsize=8, color=PALETTE["text"])

    score_title = f"{float(overall_val):.0f}/100" if is_finite_number(overall_val) else "N/A"
    ax1.set_title(f"Weighted Risk: {r_dict.get('level', 'UNAVAILABLE')} ({score_title})", color=PALETTE["text"], fontsize=10, weight="bold")
    obs_disp = f"{float(obs_val):.0f}" if is_finite_number(obs_val) else "N/A"
    fc_disp = f"{float(fc_val):.0f}" if is_finite_number(fc_val) else "N/A"
    bl_disp = f"{float(overall_val):.0f}" if is_finite_number(overall_val) else "UNAVAILABLE"
    ax1.text(0.98, 0.04, f"obs {obs_disp} | forecast {fc_disp} | blended {bl_disp}", transform=ax1.transAxes, ha="right", va="bottom", fontsize=7, color=PALETTE["muted"])
    ax1.grid(axis="y", visible=False)
    return save_figure(fig, dest_path)
