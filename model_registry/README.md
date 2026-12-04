# Model Registry & Evidence-Backed Model Cards (v6.2)

Models advance strictly through `EXPERIMENTAL -> SHADOW -> CANDIDATE -> OPERATIONAL` under `PromotionGate` (`src/solar_mission_control/verification/promotion_gate.py`). Any candidate failing predeclared criteria on the untouched evaluation window is retained as `EXPERIMENTAL`.

## Published Model Cards
- [operational_ensemble.md](model_cards/operational_ensemble.md) — `smc_operational_ensemble` (`6.2.0`, `OPERATIONAL`)
- [candidate_phys_ridge.md](model_cards/candidate_phys_ridge.md) — `smc_candidate_phys_ridge` (`6.2.0`, `OPERATIONAL`, top overall skill `0.349`)
- [physical_model.md](model_cards/physical_model.md) — `smc_candidate_physical_only` (`6.2.0`, `OPERATIONAL`)
- [ridge_model.md](model_cards/ridge_model.md) — `smc_candidate_ridge_only` (`6.2.0`, ensemble-member recommended; documents storm-peak overshoot `-38.30 nT`)
- [onnx_model_template.md](model_cards/onnx_model_template.md) — `smc_onnx_dst` (`EXPERIMENTAL` gate template)

## Evaluation Evidence
- Registry snapshot: [v6_2_registry_snapshot.json](v6_2_registry_snapshot.json)
- Full v6.2 evaluation report: [forecast_value_v6_2.md](../docs/forecast_value_v6_2.md)
- Frozen dataset & manifest: [datasets/v6_2_eval/README.md](../datasets/v6_2_eval/README.md)
