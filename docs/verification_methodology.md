# Verification Methodology & Release Gates

Models advance through `EXPERIMENTAL -> SHADOW -> CANDIDATE -> OPERATIONAL`.
Promotion to `OPERATIONAL` is gated by `PromotionGate`:
- Availability-aware evaluation excluding `UNKNOWN_LEGACY` rows without provenance.
- Expanding-window purged walk-forward splits (`purge_gap_hours >= max_horizon`).
- Quantitative skill vs issuance-time persistence + 95% bootstrap CI.
- Storm vs quiet regime breakdown.
- Both split-conformal empirical coverage and mean interval width.
- Verification on an untouched evaluation holdout window and missing-data / L1 source-switch stability.
