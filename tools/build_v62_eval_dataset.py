"""Freeze the deterministic v6.2 720-hour heliophysics evaluation dataset & manifest."""

from __future__ import annotations

import hashlib
import json
import math
import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from solar_mission_control.science.coupling import dawn_dusk_electric_field_mv_m, dynamic_pressure_npa, newell_coupling  # noqa: E402

DATASET_ID = "smc_eval_v6_2_frozen"
DATASET_VERSION = "6.2.0"
RNG_SEED = 20260602
START_UTC = datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc)
TOTAL_HOURS = 720
TRAIN_END_IDX = 359  # 0..359 (15 days)
PURGE_START_IDX = 360
PURGE_END_IDX = 365  # 6-hour purge gap >= max horizon (6h)
EVAL_START_IDX = 366  # 366..719 (~14.75 days)


def _split_for_idx(i: int) -> str:
    if i <= TRAIN_END_IDX:
        return "train_calibration"
    if i <= PURGE_END_IDX:
        return "purge_gap"
    return "untouched_eval"


def _storm_forcing(i: int) -> tuple[float, float, float]:
    """Return (extra_speed_kms, extra_density_cc, southward_bz_nt) for realistic storm episodes."""
    # Train storms: moderate (~h 96) and strong (~h 230)
    # Untouched eval storms:
    #   1) Moderate G2 ICME (~h 408)
    #   2) Intense G3/G4 ICME (~h 516)
    #   3) CIR / HSS double-dip (~h 628, ~h 646)
    storms = [
        (96, 55.0, 220.0, 12.0, -14.5),
        (230, 82.0, 320.0, 18.0, -20.0),
        (408, 70.0, 260.0, 14.0, -15.5),
        (516, 130.0, 410.0, 24.0, -26.0),
        (628, 60.0, 210.0, 11.0, -13.5),
        (648, 52.0, 240.0, 9.0, -12.0),
    ]
    dv = 0.0
    dn = 0.0
    dbz = 0.0
    for peak_h, width_factor, amp_v, amp_n, amp_bz in storms:
        dt = i - peak_h
        if -8 <= dt <= 28:
            # Asymmetric sheath + ejecta profile
            rise = math.exp(-((dt / 4.2) ** 2)) if dt < 0 else math.exp(-(dt / (width_factor / 10.0)))
            dv += amp_v * rise
            dn += amp_n * math.exp(-(((dt + 2.0) / 4.5) ** 2))
            dbz += amp_bz * rise
    return dv, dn, dbz


def build_eval_dataset(out_dir: Path | None = None) -> Dict[str, Any]:
    target_dir = out_dir or (REPO_ROOT / "datasets" / "v6_2_eval")
    target_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(RNG_SEED)

    # Source switch windows (DSCOVR <-> ACE) in both train and untouched_eval
    switch_ranges = [
        (140, 148),
        (290, 298),
        (415, 424),  # During G2 storm in untouched_eval
        (485, 492),  # Quiet period in untouched_eval
        (522, 530),  # During G3/G4 storm in untouched_eval
        (652, 660),  # During CIR recovery in untouched_eval
    ]
    switch_hours = {h for lo, hi in switch_ranges for h in range(lo, hi + 1)}

    # Degraded/missing-L1 and despiked hours
    degraded_hours = set(range(175, 180)) | set(range(445, 451)) | set(range(590, 596))
    despiked_hours = {62, 63, 210, 392, 412, 519, 631, 680}
    unknown_legacy_hours = set(range(20, 26)) | set(range(372, 378))

    records: List[Dict[str, Any]] = []
    dst_star = -8.0

    for i in range(TOTAL_HOURS):
        ts = START_UTC + timedelta(hours=i)
        split = _split_for_idx(i)
        dv, dn, dbz = _storm_forcing(i)

        base_speed = 385.0 + 35.0 * math.sin(2.0 * math.pi * i / 168.0) + rng.gauss(0.0, 12.0)
        speed = max(290.0, min(980.0, base_speed + dv))

        base_dens = 4.8 + 1.5 * math.cos(2.0 * math.pi * i / 120.0) + rng.gauss(0.0, 0.8)
        density = max(1.2, min(42.0, base_dens + dn))

        bz = max(-32.0, min(14.0, 0.8 * math.sin(2.0 * math.pi * i / 37.0) + dbz + rng.gauss(0.0, 1.4)))
        by = 2.0 * math.cos(2.0 * math.pi * i / 29.0) + rng.gauss(0.0, 1.5)
        bt = math.sqrt(bz * bz + by * by + 9.0)

        # Source switch introduces small realistic inter-spacecraft L1 bias
        switched = i in switch_hours
        l1_source = "ACE" if switched else "DSCOVR"
        if switched:
            speed += 14.0
            bz -= 0.7

        if i in degraded_hours:
            input_quality = "DEGRADED_GAP"
        elif i in despiked_hours:
            input_quality = "DESPIKED"
        else:
            input_quality = "VALID"

        pdyn = dynamic_pressure_npa(speed, density)
        ey = dawn_dusk_electric_field_mv_m(speed, bz)
        nc = newell_coupling(speed, by, bz)

        # Physical ring current ODE step + substorm noise
        ey_pos = max(0.0, ey - 0.5)
        q_inject = -4.4 * ey_pos
        tau_h = max(3.0, 2.4 * math.exp(9.74 / (4.69 + max(0.0, ey))))
        dst_star = dst_star + (q_inject - dst_star / tau_h) + rng.gauss(0.0, 2.2)
        revised_dst = round(max(-450.0, min(50.0, dst_star + 7.26 * math.sqrt(max(0.05, pdyn)) - 11.0)), 2)

        # Provisional quicklook Dst has modest real-time baseline/telemetry noise (+15m availability)
        prov_noise = rng.gauss(0.0, 2.8) + (-3.5 if revised_dst <= -80.0 else 0.0)
        provisional_dst = round(revised_dst + prov_noise, 2)

        kp_est = round(min(9.0, max(0.0, 1.0 + max(0.0, -revised_dst) / 23.0 + rng.gauss(0.0, 0.2))), 2)

        is_legacy = i in unknown_legacy_hours
        availability_status = "UNKNOWN_LEGACY" if is_legacy else "KNOWN"
        first_seen = None if is_legacy else (ts + timedelta(minutes=15)).isoformat()
        rev_first_seen = None if is_legacy else (ts + timedelta(hours=48)).isoformat()

        records.append({
            "hour_index": i,
            "timestamp": ts.isoformat(),
            "split": split,
            "l1_source": l1_source,
            "source_switched": switched,
            "input_quality": input_quality,
            "speed_kms": round(speed, 2),
            "density_cc": round(density, 2),
            "bz_nt": round(bz, 2),
            "by_nt": round(by, 2),
            "bt_nt": round(bt, 2),
            "pdyn_npa": round(pdyn, 3),
            "ey_mv_m": round(ey, 3),
            "newell_coupling": round(nc, 1),
            "kp": kp_est,
            "provisional_dst_nt": provisional_dst,
            "revised_dst_nt": revised_dst,
            "availability_status": availability_status,
            "first_seen_at": first_seen,
            "revised_first_seen_at": rev_first_seen,
        })

    dataset_obj = {
        "dataset_id": DATASET_ID,
        "version": DATASET_VERSION,
        "seed": RNG_SEED,
        "records": records,
    }
    dataset_path = target_dir / "eval_dataset_v6_2.json"
    dataset_bytes = (json.dumps(dataset_obj, indent=2, sort_keys=True) + "\n").encode("utf-8")
    dataset_path.write_bytes(dataset_bytes)
    dataset_sha = hashlib.sha256(dataset_bytes).hexdigest()

    manifest = {
        "dataset_id": DATASET_ID,
        "version": DATASET_VERSION,
        "seed": RNG_SEED,
        "dataset_file": "eval_dataset_v6_2.json",
        "sha256": dataset_sha,
        "record_count": len(records),
        "start_utc": records[0]["timestamp"],
        "end_utc": records[-1]["timestamp"],
        "splits": {
            "train_calibration": {
                "start_idx": 0,
                "end_idx": TRAIN_END_IDX,
                "count": TRAIN_END_IDX + 1,
                "start_utc": records[0]["timestamp"],
                "end_utc": records[TRAIN_END_IDX]["timestamp"],
            },
            "purge_gap": {
                "start_idx": PURGE_START_IDX,
                "end_idx": PURGE_END_IDX,
                "count": PURGE_END_IDX - PURGE_START_IDX + 1,
                "hours": PURGE_END_IDX - PURGE_START_IDX + 1,
            },
            "untouched_eval": {
                "start_idx": EVAL_START_IDX,
                "end_idx": TOTAL_HOURS - 1,
                "count": TOTAL_HOURS - EVAL_START_IDX,
                "start_utc": records[EVAL_START_IDX]["timestamp"],
                "end_utc": records[-1]["timestamp"],
            },
        },
        "availability_policy": {
            "primary_truth_mode": "as_known_then",
            "primary_field": "provisional_dst_nt",
            "primary_availability_lag_minutes": 15,
            "secondary_truth_mode": "final_revised_truth",
            "secondary_field": "revised_dst_nt",
            "secondary_availability_lag_hours": 48,
            "allow_legacy": False,
            "unknown_legacy_count": len(unknown_legacy_hours),
        },
        "revision_policy": {
            "description": "Provisional quicklook Dst arrives +15m after observation hour; final Kyoto revision arrives +48h later.",
        },
        "predeclared_release_gate": {
            "min_eval_samples": 200,
            "min_skill_vs_persistence": 0.05,
            "min_storm_samples": 20,
            "min_storm_skill_vs_persistence": 0.05,
            "min_interval_coverage": 0.80,
            "max_interval_width_nt": 60.0,
            "max_false_alarm_ratio": 0.45,
            "require_positive_bootstrap_ci_lower": True,
            "require_untouched_eval_period": True,
            "require_availability_aware": True,
            "require_source_switch_checked": True,
        },
    }
    manifest_path = target_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    readme = (
        f"# Frozen Evaluation Dataset — `{DATASET_ID}` (v{DATASET_VERSION})\n\n"
        "Deterministic, checksum-pinned 720-hour (30-day) benchmark dataset used by **Solar Mission Control 6.2** "
        "to evaluate prospective forecast value, event detection, issued uncertainty intervals, and release-gate compliance.\n\n"
        "## Split & Leakage Policy\n"
        f"- **`train_calibration`** (`0..{TRAIN_END_IDX}`, 360 h): Used exclusively for causal Ridge fitting and split-conformal residual calibration.\n"
        f"- **`purge_gap`** (`{PURGE_START_IDX}..{PURGE_END_IDX}`, 6 h): Excluded from both training/calibration and evaluation (`>= max_horizon=6h`).\n"
        f"- **`untouched_eval`** (`{EVAL_START_IDX}..{TOTAL_HOURS - 1}`, 354 h): Strictly held-out prospective evaluation window containing 3 distinct geomagnetic storms (moderate G2 ICME, intense G3/G4 ICME, and CIR/HSS double-dip) plus L1 source-switch (`DSCOVR <-> ACE`), despiked, and `DEGRADED_GAP` intervals.\n\n"
        "## Availability & Revision Policies\n"
        "- **Primary (`as_known_then`):** Evaluates against `provisional_dst_nt` (`first_seen_at = timestamp + 15m`), strictly excluding `UNKNOWN_LEGACY` rows (`allow_legacy=False`).\n"
        "- **Secondary (`final_revised_truth`):** Retrospective sensitivity against `revised_dst_nt` (`+48h` Kyoto revision).\n"
        f"- **Pinned SHA-256 (`eval_dataset_v6_2.json`):** `{dataset_sha}`\n\n"
        "## Scope Note\n"
        "This frozen dataset is a reproducible synthetic-physical heliophysics benchmark (seeded `20260602`) designed for deterministic offline gate qualification, not raw historical OMNI/Kyoto archive telemetry.\n"
    )
    (target_dir / "README.md").write_text(readme, encoding="utf-8")
    return manifest


if __name__ == "__main__":
    res = build_eval_dataset()
    print(json.dumps({"dataset_id": res["dataset_id"], "sha256": res["sha256"], "records": res["record_count"]}, indent=2))
