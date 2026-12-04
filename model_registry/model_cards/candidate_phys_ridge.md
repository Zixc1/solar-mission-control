# Model Card — Physics-Informed Ridge Blend (`smc_candidate_phys_ridge`)

- **Model ID:** `smc_candidate_phys_ridge`
- **Version / Stage:** `6.2.0` (`OPERATIONAL` — cleared v6.2 predeclared release gate; top overall skill)
- **Family:** Physics-informed weighted blend (`0.65 * Burton/OBrien-McPherron ODE + 0.35 * Causal L2 Ridge`) with `single_member_physical` and `persistence_only_fallback`
- **Inputs:** Selected L1 solar wind (`V`, `Bz`, `Pdyn`, `Ey`, `Newell`), current `Dst` (`nT`)
- **Outputs:** Multi-horizon `Dst` (`1h`, `3h`, `6h` `dst:hourly_point_estimate`), derived `Kp`, split-conformal 90% intervals

## Measured Untouched-Holdout Performance (`smc_eval_v6_2_frozen`, `as_known_then`, `N = 1034`)
- **Overall:** MAE `7.83 nT`, RMSE `15.93 nT`, Skill vs Persistence `0.349`, Skill vs Climatology `0.717`
- **By Horizon:** `1h` RMSE `5.29 nT` (skill `0.369`), `3h` RMSE `11.06 nT` (skill `0.463`), `6h` RMSE `24.81 nT` (skill `0.315`)
- **By Regime:** `quiet` RMSE `6.36 nT` (skill `0.135`), `active_minor` RMSE `7.37 nT` (skill `0.448`), `moderate_storm` RMSE `15.06 nT` (skill `0.344`), `intense_storm` RMSE `33.56 nT` (skill `0.364`)
- **By Input Quality:** `VALID` RMSE `16.19 nT` (skill `0.352`), `DESPIKED` RMSE `9.51 nT` (skill `0.238`), `DEGRADED_GAP` RMSE `9.73 nT` (`persistence_only_fallback`, skill `0.000`)
- **Source-Switch (`DSCOVR <-> ACE`):** `steady_source` skill `0.334`, `source_switched` skill `0.652`
- **3h Event Detection:** `4/4` episodes detected (`0` missed, `0` false-alarm episodes), POD `0.934`, FAR `0.017`, CSI `0.919`, Mean Onset Err `-6.25 h`, Mean Peak Magnitude Err `-21.34 nT`, Recovery MAE `5.65 nT` (bias `-0.69 nT`)
- **Issued 90% Conformal Intervals:** Overall coverage `0.898`, mean width `27.9 nT`, Winkler score `69.5` (best among all models)

## Strengths & Failure Cases
- **Strengths:** Best overall RMSE (`15.93 nT`), lowest Winkler interval score (`69.5`), lowest recovery bias (`-0.69 nT`), and resilient across L1 source switches.
- **Failure Cases:** Global split-conformal intervals under-cover `intense_storm` hours (`0.684` coverage vs `0.974` in `quiet`); `6h` RMSE rises to `24.81 nT` during fast ICME sheath arrivals.

## Unsupported Uses
- Do **not** deploy without L1 freshness/quality gating or treat globally calibrated intervals as conditionally calibrated for `Dst <= -100 nT` storms.
