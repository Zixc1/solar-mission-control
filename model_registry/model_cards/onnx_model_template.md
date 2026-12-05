# Model Card Template — Optional ONNX Nowcast Member (`smc_onnx_dst`)

- **Model ID:** `smc_onnx_dst`
- **Lifecycle Stage:** `EXPERIMENTAL` (must remain `EXPERIMENTAL` until clearing all predeclared `PromotionCriteria` on `smc_eval_v6_2_frozen` or successor untouched holdout)
- **Family:** Optional ONNX Runtime neural/tabular member (`nowcasting/onnx_model.py`, `nowcasting/onnx_export.py`)
- **Supported Input Schemas (`float32`, shape `[batch, D]`):**
  - **6-feature baseline (`D = 6`):** `[dst_nt, ey_mv_m, newell_coupling, speed_kms, pdyn_npa, horizon_hours]`
  - **11-feature dynamic coupling (`D = 11`):** adds `[southward_bz5_hours_6h, southward_bz10_hours_6h, cum_newell_6h, cum_ey_pos_6h, speed_std_6h]`
  - `OnnxNowcastMember.predict_from_vector()` auto-detects `D` from the loaded ONNX graph's input shape.

## Runtime Safety & Provenance Guards (`nowcasting/onnx_model.py`)
- **Non-finite rejection:** Any `NaN`/`Inf` in input features or model output causes `predict()` to return `None` (member omitted cleanly).
- **Dimension guard:** Rejects inputs whose length does not match the ONNX graph's static `expected_input_dim`.
- **Physical clamping:** Outputs are clamped to `[-600.0, 100.0] nT` and rounded to 2 decimal places.
- **Provenance:** `OnnxNowcastMember.metadata()` records `sha256`, `input_name`, `expected_input_dim`, and `load_error`.

## Training, Export & Shadow Evaluation Workflow
1. Train causally on the frozen `train_calibration` split and export ONNX opset-13 without leakage:
   ```bash
   python tools/train_export_onnx_dst.py --output smc-runtime/private/models/smc_dst.onnx --feature-set 11 --arch linear --evaluate-holdout
   ```
2. Evaluate side-by-side in shadow mode (`onnx_only` or `phys_onnx`) via `nowcasting/shadow.py`.
3. Enable operationally (`nowcasting.onnx_model_path`) only after passing the release gate below.

## Mandatory v6.2 Promotion Checklist (Predeclared Gate)
1. `eval_samples >= 200` on untouched holdout (`purge_gap_hours >= 6`, `allow_legacy=False`)
2. `skill_vs_persistence >= 0.05` AND 95% bootstrap CI lower bound `> 0.0`
3. `storm_samples >= 20` AND `storm_skill_vs_persistence >= 0.05`
4. Issued 90% conformal interval coverage `>= 0.80` AND mean width `<= 60.0 nT`
5. Storm false-alarm ratio `<= 0.45` AND verified stability across `source_switched` / `DEGRADED_GAP` regimes

## Unsupported Uses
- Never promote an ONNX artifact directly to `OPERATIONAL` without passing `evaluate_promotion_gate()` and publishing an evidence-backed model card.
- Never allow missing ONNX files or runtime errors to crash operational nowcasting; fail closed and omit the member cleanly.
