# Model Card — Causal L2 Ridge Regression Nowcaster (`smc_candidate_ridge_only`)

- **Model ID:** `smc_ridge_dst` / `smc_candidate_ridge_only`
- **Version / Stage:** `6.2.0` (`OPERATIONAL` on frozen gate; **recommended as ensemble/blend member only, not standalone** due to storm-peak overshoot)
- **Family:** L2-regularized linear model fit strictly on causal `(t -> t+h)` feature pairs (`train_calibration` split)
- **Validation Policy:** Expanding-window purged walk-forward CV with `purge_gap_hours >= max(horizons_hours)` and `first_seen_at` availability filtering (`allow_legacy=False`)

## Measured Untouched-Holdout Performance (`smc_eval_v6_2_frozen`, `as_known_then`, `N = 1034`)
- **Overall:** MAE `8.84 nT`, RMSE `17.79 nT`, Skill vs Persistence `0.274` (weakest of all 4 models), Skill vs Climatology `0.684`
- **Storm Regime (`Dst <= -50 nT`):** Storm Skill vs Persistence `0.281`
- **3h Event Detection:** `4/4` episodes detected, POD `0.959`, FAR `0.009`, CSI `0.951`, Mean Onset Err `-11.25 h`, **Mean Peak Magnitude Err `-38.30 nT`** (largest storm-peak overshoot), **Recovery MAE `7.39 nT`** (worst recovery tracking)
- **Issued 90% Conformal Intervals:** Empirical coverage `0.885`, mean width `31.5 nT` (widest), Winkler score `75.8` (worst)

## Strengths & Failure Cases
- **Strengths:** Low false-alarm ratio (`0.009`) and fast closed-form causal fitting when `>= 24` aligned hours exist.
- **Failure Cases:** Linear extrapolation overshoots intense storm peaks (`-38.30 nT` mean peak error vs `-11.08 nT` for the operational ensemble) and degrades post-peak recovery accuracy (`7.39 nT` MAE vs `5.65 nT` for `phys_ridge`). Requires `>= 24` aligned hours or falls back to `persistence_only_fallback`.

## Unsupported Uses
- Do **not** deploy standalone for extreme/Carrington-class storm peak magnitude estimation or when `< 24` hours of aligned L1+Dst history are available. Always pair with the physical ring-current model.
