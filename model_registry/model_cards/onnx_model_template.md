# Model Card Template — Optional ONNX Nowcast Member (`smc_onnx_dst`)

- **Model ID:** `smc_onnx_dst`
- **Lifecycle Stage:** `EXPERIMENTAL` (must remain `EXPERIMENTAL` until clearing all predeclared `PromotionCriteria` on `smc_eval_v6_2_frozen` or successor untouched holdout)
- **Family:** Optional ONNX Runtime neural/tabular member (`nowcasting/onnx_model.py`)
- **Inputs:** `[dst_nt, ey_mv_m, newell_coupling, speed_kms, pdyn_npa, horizon_hours]`

## Mandatory v6.2 Promotion Checklist (Predeclared Gate)
1. `eval_samples >= 200` on untouched holdout (`purge_gap_hours >= 6`, `allow_legacy=False`)
2. `skill_vs_persistence >= 0.05` AND 95% bootstrap CI lower bound `> 0.0`
3. `storm_samples >= 20` AND `storm_skill_vs_persistence >= 0.05`
4. Issued 90% conformal interval coverage `>= 0.80` AND mean width `<= 60.0 nT`
5. Storm false-alarm ratio `<= 0.45` AND verified stability across `source_switched` / `DEGRADED_GAP` regimes

## Unsupported Uses
- Never promote an ONNX artifact directly to `OPERATIONAL` without passing `evaluate_promotion_gate()` and publishing an evidence-backed model card.
- Never allow missing ONNX files or runtime errors to crash operational nowcasting; fail closed and omit the member cleanly.
