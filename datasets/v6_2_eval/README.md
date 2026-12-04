# Frozen Evaluation Dataset — `smc_eval_v6_2_frozen` (v6.2.0)

Deterministic, checksum-pinned 720-hour (30-day) benchmark dataset used by **Solar Mission Control 6.2** to evaluate prospective forecast value, event detection, issued uncertainty intervals, and release-gate compliance.

## Split & Leakage Policy
- **`train_calibration`** (`0..359`, 360 h): Used exclusively for causal Ridge fitting and split-conformal residual calibration.
- **`purge_gap`** (`360..365`, 6 h): Excluded from both training/calibration and evaluation (`>= max_horizon=6h`).
- **`untouched_eval`** (`366..719`, 354 h): Strictly held-out prospective evaluation window containing 3 distinct geomagnetic storms (moderate G2 ICME, intense G3/G4 ICME, and CIR/HSS double-dip) plus L1 source-switch (`DSCOVR <-> ACE`), despiked, and `DEGRADED_GAP` intervals.

## Availability & Revision Policies
- **Primary (`as_known_then`):** Evaluates against `provisional_dst_nt` (`first_seen_at = timestamp + 15m`), strictly excluding `UNKNOWN_LEGACY` rows (`allow_legacy=False`).
- **Secondary (`final_revised_truth`):** Retrospective sensitivity against `revised_dst_nt` (`+48h` Kyoto revision).
- **Pinned SHA-256 (`eval_dataset_v6_2.json`):** `98b1a4d1adb17342b242c3c8b7c967d276053402536bf4069b6ab3bd11850a0b`

## Scope Note
This frozen dataset is a reproducible synthetic-physical heliophysics benchmark (seeded `20260602`) designed for deterministic offline gate qualification, not raw historical OMNI/Kyoto archive telemetry.
