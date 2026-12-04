# Model Card — Physical Ring-Current Model (`smc_candidate_physical_only`)

- **Model ID:** `smc_physical_dst` / `smc_candidate_physical_only`
- **Version / Stage:** `6.2.0` (`OPERATIONAL` — cleared v6.2 predeclared release gate)
- **Family:** Analytical Burton (1975) / O'Brien-McPherron (2000) solar-wind-driven ring-current ODE
- **Inputs:** Current Kyoto/SWPC `Dst` (`nT`), L1 convection electric field `Ey = -V * Bz * 1e-3` (`mV/m`), dynamic pressure `Pdyn` (`nPa`)
- **Outputs:** Multi-horizon hourly `Dst` point estimate (`dst:hourly_point_estimate`) + split-conformal 90% intervals

## Measured Untouched-Holdout Performance (`smc_eval_v6_2_frozen`, `as_known_then`, `N = 1034`)
- **Overall:** MAE `8.20 nT`, RMSE `16.68 nT`, Skill vs Persistence `0.319`, Skill vs Climatology `0.703`
- **Storm Regime (`Dst <= -50 nT`):** Storm Skill vs Persistence `0.330`
- **3h Event Detection:** `4/4` episodes detected (`0` missed, `0` false-alarm episodes), POD `0.943`, FAR `0.017`, CSI `0.927`, Mean Peak Magnitude Err `-12.21 nT`, Recovery MAE `5.64 nT` (bias `-1.66 nT`)
- **Issued 90% Conformal Intervals:** Empirical coverage `0.870`, mean width `26.2 nT`, Winkler score `72.6`

## Strengths & Failure Cases
- **Strengths:** Zero training-history requirement (`N >= 1` current hour), strong storm peak fidelity (`-12.21 nT` mean peak error), and fast recovery tracking (`5.64 nT` MAE).
- **Failure Cases:** Does not resolve ring-current asymmetry or substorm injections; relies on L1-to-magnetopause propagation assumptions; falls back to `persistence_only_fallback` during `DEGRADED_GAP` L1 outages.

## Unsupported Uses
- Do **not** use during sustained L1 plasma/IMF dropouts without persistence fallback, or as a standalone proxy for regional ground-induced currents (`dB/dt`).
