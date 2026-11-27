# Model Card — Causal L2 Ridge Regression Nowcaster

- **Model ID**: `smc_ridge_dst`
- **Family**: L2-regularized linear model fit strictly on causal `(t -> t+h)` feature pairs.
- **Validation Policy**: Expanding-window purged walk-forward CV with `purge_gap_hours >= max(horizons_hours)` and `feature_available_at` ordering.
- **Known Limitations**: Extrapolates linearly during extreme Carrington-class storms; always paired with physical member and evaluated against issuance-time persistence.
