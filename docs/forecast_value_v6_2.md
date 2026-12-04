# Solar Mission Control 6.2.0 — Forecast Value & Release-Gate Evaluation

- **Frozen Dataset:** `smc_eval_v6_2_frozen` (`720` h, SHA-256 `98b1a4d1adb17342...`)
- **Train/Calibration:** `2026-01-01T00:00:00+00:00` .. `2026-01-15T23:00:00+00:00` (`360` h)
- **Purge Gap:** `6` h (`>= max_horizon=6h`)
- **Untouched Holdout:** `2026-01-16T06:00:00+00:00` .. `2026-01-30T23:00:00+00:00` (`354` h, `allow_legacy=False`)

---

## 1. Executive Model Comparison (`as_known_then` on Untouched Holdout)

| Model ID | Stage | N | MAE (nT) | RMSE (nT) | Skill vs Persistence | 95% CI | Skill vs Climatology | Storm Skill | 90% Cov / Width (nT) / Winkler | Gate |
|---|---|---:|---:|---:|---:|---|---:|---:|---|---|
| `smc_baseline_persistence` | `BASELINE` | 1034 | 12.38 | 24.48 | -0.000 | [-0.000, 0.000] | 0.565 | 0.000 | 0.873 / 41.0 / 109.1 | Baseline |
| `smc_baseline_climatology` | `BASELINE` | 1034 | 38.25 | 56.23 | -1.297 | [-1.713, -0.986] | 0.000 | -1.303 | 0.942 / 222.1 / 284.8 | Baseline |
| `smc_operational_ensemble` | `OPERATIONAL` | 1034 | 8.35 | 17.01 | 0.305 | [0.250, 0.358] | 0.698 | 0.316 | 0.894 / 30.1 / 73.1 | **PASS** |
| `smc_candidate_phys_ridge` | `OPERATIONAL` | 1034 | 7.83 | 15.93 | 0.349 | [0.275, 0.420] | 0.717 | 0.360 | 0.898 / 27.9 / 69.5 | **PASS** |
| `smc_candidate_physical_only` | `OPERATIONAL` | 1034 | 8.20 | 16.68 | 0.319 | [0.260, 0.385] | 0.703 | 0.330 | 0.870 / 26.2 / 72.6 | **PASS** |
| `smc_candidate_ridge_only` | `OPERATIONAL` | 1034 | 8.84 | 17.79 | 0.274 | [0.117, 0.369] | 0.684 | 0.281 | 0.885 / 31.5 / 75.8 | **PASS** |

---

## 2. Predeclared Release-Gate Dispositions

Candidates failing any predeclared criterion are strictly blocked from `OPERATIONAL` and retained as `EXPERIMENTAL`.

| Model ID | Final Stage | Verdict | Failures (if any) |
|---|---|---|---|
| `smc_operational_ensemble` | `OPERATIONAL` | **PASS** | None |
| `smc_candidate_phys_ridge` | `OPERATIONAL` | **PASS** | None |
| `smc_candidate_physical_only` | `OPERATIONAL` | **PASS** | None |
| `smc_candidate_ridge_only` | `OPERATIONAL` | **PASS** | None |

---

## 3. Five-Axis Performance Breakdowns (`smc_candidate_phys_ridge`)

### 3.1 By Forecast Horizon

| Bucket | N | MAE (nT) | RMSE (nT) | Skill vs Persistence | Coverage | Mean Width (nT) | Winkler |
|---|---:|---:|---:|---:|---:|---:|---:|
| `1h` | 347 | 4.16 | 5.29 | 0.369 | 0.942 | 18.7 | 22.5 |
| `3h` | 345 | 7.02 | 11.06 | 0.463 | 0.881 | 25.5 | 54.7 |
| `6h` | 342 | 12.39 | 24.81 | 0.315 | 0.871 | 39.6 | 131.9 |

### 3.2 By Activity Regime

| Bucket | N | MAE (nT) | RMSE (nT) | Skill vs Persistence | Coverage | Mean Width (nT) | Winkler |
|---|---:|---:|---:|---:|---:|---:|---:|
| `active_minor` | 90 | 5.09 | 7.37 | 0.448 | 0.900 | 27.9 | 36.5 |
| `intense_storm` | 168 | 18.39 | 33.56 | 0.364 | 0.684 | 27.9 | 216.0 |
| `moderate_storm` | 198 | 8.55 | 15.06 | 0.344 | 0.859 | 27.9 | 77.1 |
| `non_storm` | 668 | 4.97 | 6.50 | 0.227 | 0.964 | 27.9 | 30.3 |
| `quiet` | 578 | 4.95 | 6.36 | 0.135 | 0.974 | 27.8 | 29.4 |
| `storm` | 366 | 13.07 | 25.30 | 0.360 | 0.779 | 27.9 | 140.9 |

### 3.3 By Input Quality

| Bucket | N | MAE (nT) | RMSE (nT) | Skill vs Persistence | Coverage | Mean Width (nT) | Winkler |
|---|---:|---:|---:|---:|---:|---:|---:|
| `DEGRADED_GAP` | 36 | 7.45 | 9.73 | 0.000 | 0.861 | 27.9 | 37.9 |
| `DESPIKED` | 15 | 6.01 | 9.51 | 0.238 | 0.933 | 27.9 | 41.6 |
| `VALID` | 983 | 7.88 | 16.19 | 0.352 | 0.899 | 27.9 | 71.0 |

### 3.4 By Source-Switch Condition

| Bucket | N | MAE (nT) | RMSE (nT) | Skill vs Persistence | Coverage | Mean Width (nT) | Winkler |
|---|---:|---:|---:|---:|---:|---:|---:|
| `source_switched` | 108 | 5.30 | 6.65 | 0.652 | 0.954 | 27.9 | 29.6 |
| `steady_source` | 926 | 8.13 | 16.68 | 0.334 | 0.892 | 27.9 | 74.1 |

### 3.5 By Model / Fallback Mode

| Bucket | N | MAE (nT) | RMSE (nT) | Skill vs Persistence | Coverage | Mean Width (nT) | Winkler |
|---|---:|---:|---:|---:|---:|---:|---:|
| `persistence_only_fallback` | 36 | 7.45 | 9.73 | 0.000 | 0.861 | 27.9 | 37.9 |
| `phys_ridge_blend` | 998 | 7.85 | 16.11 | 0.352 | 0.900 | 27.9 | 70.6 |

### 3.6 Operational Ensemble Fallback Modes (`smc_operational_ensemble`)

| Bucket | N | MAE (nT) | RMSE (nT) | Skill vs Persistence | Coverage | Mean Width (nT) | Winkler |
|---|---:|---:|---:|---:|---:|---:|---:|
| `full_ensemble` | 998 | 8.39 | 17.21 | 0.307 | 0.895 | 30.1 | 74.4 |
| `persistence_only_fallback` | 36 | 7.45 | 9.73 | 0.000 | 0.861 | 30.1 | 36.8 |

---

## 4. Event-Oriented Storm Evaluation (3h Horizon, Threshold <= -50 nT)

| Model ID | Observed Episodes | Detected | Missed | False Alarm Episodes | POD | FAR | CSI | Mean Onset Err (h) | Mean Peak Mag Err (nT) | Recovery MAE / Bias (nT) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `smc_baseline_persistence` | 4 | 4 | 0 | 0 | 0.926 | 0.074 | 0.863 | -9.50 | -1.26 | 11.40 / -9.55 |
| `smc_baseline_climatology` | 4 | 0 | 4 | 0 | 0.000 | N/A | 0.000 | N/A | +110.74 | 61.09 / +61.09 |
| `smc_operational_ensemble` | 4 | 4 | 0 | 0 | 0.943 | 0.034 | 0.913 | -6.25 | -11.08 | 5.93 / -3.36 |
| `smc_candidate_phys_ridge` | 4 | 4 | 0 | 0 | 0.934 | 0.017 | 0.919 | -6.25 | -21.34 | 5.65 / -0.69 |
| `smc_candidate_physical_only` | 4 | 4 | 0 | 0 | 0.943 | 0.017 | 0.927 | -6.25 | -12.21 | 5.64 / -1.66 |
| `smc_candidate_ridge_only` | 4 | 4 | 0 | 0 | 0.959 | 0.009 | 0.951 | -11.25 | -38.30 | 7.39 / +1.11 |

---

## 5. Truth Revision Sensitivity (`as_known_then` vs. `final_revised_truth`)

| Model ID | `as_known_then` RMSE | `final_revised_truth` RMSE | `as_known_then` Skill | `final_revised_truth` Skill |
|---|---:|---:|---:|---:|
| `smc_baseline_persistence` | 24.48 | 23.93 | -0.000 | 0.000 |
| `smc_baseline_climatology` | 56.23 | 54.51 | -1.297 | -1.277 |
| `smc_operational_ensemble` | 17.01 | 16.46 | 0.305 | 0.312 |
| `smc_candidate_phys_ridge` | 15.93 | 15.45 | 0.349 | 0.354 |
| `smc_candidate_physical_only` | 16.68 | 16.17 | 0.319 | 0.324 |
| `smc_candidate_ridge_only` | 17.79 | 17.45 | 0.274 | 0.271 |

---

## 6. Key Findings: Where Models Outperform vs. Fail Baselines

- **Overall & Horizon Value:** `smc_candidate_phys_ridge` (`RMSE 15.93 nT`, skill `0.349`) and `smc_candidate_physical_only` (`RMSE 16.68 nT`, skill `0.319`) outperform both persistence (`24.48 nT`) and climatology (`56.23 nT`) across `1h`, `3h`, and `6h` horizons and `source_switched` windows.
- **Where Linear-Only Fails to Match Physics:** `smc_candidate_ridge_only` has the weakest skill (`0.274`), highest storm peak error (`-38.30 nT`), and worse post-peak recovery MAE (`7.39 nT` vs `5.65 nT` for `smc_candidate_phys_ridge`).
- **Uncertainty Caveat (Intense Storms):** Global split-conformal intervals (`27.9 nT` mean width for `smc_candidate_phys_ridge`) achieve `0.898` overall coverage (`>= 0.80`), but under-cover `intense_storm` hours (`0.684`), motivating regime-conditional conformal calibration in future work.
- **Degraded Input Behavior:** During `DEGRADED_GAP` L1 outages, models deterministically fall back to `persistence_only_fallback` (`skill = 0.000` vs persistence) rather than emitting corrupt L1-driven predictions.
- **Release-Gate Outcome:** All 4 evaluated models cleared the predeclared v6.2 release gate on the untouched holdout; `smc_candidate_phys_ridge` achieved the lowest RMSE (`15.93 nT`) and highest skill vs persistence (`0.349`).
