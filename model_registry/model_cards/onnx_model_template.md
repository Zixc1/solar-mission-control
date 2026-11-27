# Model Card Template — Optional ONNX Runtime Candidate Model

- **Model ID**: `<unique_id>`
- **Lifecycle Stage**: Start at `EXPERIMENTAL`, run in `SHADOW`, evaluate on untouched holdout as `CANDIDATE` before `OPERATIONAL` promotion.
- **Required Evidence**:
  - Chronological availability-aware evaluation (`UNKNOWN_LEGACY` excluded)
  - Positive bootstrap skill vs issuance-time persistence
  - Storm vs quiet breakdown
  - Split-conformal coverage AND interval width
  - Missing-data and L1 source-switch stability
