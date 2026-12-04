# Model Card — Operational Ensemble (`smc_operational_ensemble`)

- **Model ID:** `smc_operational_ensemble`
- **Version / Stage:** `6.2.0` (`OPERATIONAL` — cleared v6.2 predeclared release gate)
- **Family:** Physical ODE (Burton/O'Brien-McPherron) + Causal L2 Ridge + Issuance Persistence equal-weight ensemble (`combine_real_members`)
- **Inputs:** Selected L1 solar wind (`V`, `Bz`, `Pdyn`, `Ey`, `Newell`), current Kyoto/SWPC `Dst` (`nT`), `Kp`
- **Outputs:** Multi-horizon `Dst` (`1h`, `3h`, `6h` `dst:hourly_point_estimate`), derived `Kp` estimate (`kp:three_hour_interval`), split-conformal 90% intervals, and diagnostic `ensemble_spread_nt` (`member_disagreement_diagnostic_only`)

## Measured Untouched-Holdout Performance (`smc_eval_v6_2_frozen`, `as_known_then`, `N = 1034`)
- **Overall:** MAE `8.35 nT`, RMSE `17.01 nT`, Skill vs Persistence `0.305`, Skill vs Climatology `0.698`
- **Storm Regime (`Dst <= -50 nT`):** Storm Skill vs Persistence `0.316`
- **3h Event Detection:** `4/4` observed storm episodes detected (`0` missed, `0` false-alarm episodes), POD `0.943`, FAR `0.034`, CSI `0.913`, Mean Peak Magnitude Error `-11.08 nT`, Recovery MAE `5.93 nT` (bias `-3.36 nT`)
- **Issued 90% Conformal Intervals:** Empirical coverage `0.894`, mean width `30.1 nT`, Winkler score `73.1`
- **Fallback Modes:** `full_ensemble` (`N = 998`, RMSE `17.21 nT`, skill `0.307`) and `persistence_only_fallback` during `DEGRADED_GAP` L1 outages (`N = 36`, RMSE `9.73 nT`, skill `0.000`)

## Strengths & Failure Cases
- **Strengths:** Graceful degradation when Ridge history is short (`physical_plus_persistence_fallback`) or L1 telemetry drops (`persistence_only_fallback`); passes all predeclared continuous, storm, coverage, and width criteria.
- **Failure Cases:** Slightly higher RMSE (`17.01 nT`) than `smc_candidate_phys_ridge` (`15.93 nT`) because equal weighting includes persistence; global conformal intervals under-cover intense storms relative to quiet periods.

## Unsupported Uses
- Do **not** use for Carrington-class (`Dst < -400 nT`) extreme forecasting without recalibration, sub-hour substorm onset prediction, or treating `ensemble_spread_nt` as a calibrated Gaussian confidence interval.
