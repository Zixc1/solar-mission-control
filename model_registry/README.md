# Model Registry

Models progress strictly through:

`EXPERIMENTAL -> SHADOW -> CANDIDATE -> OPERATIONAL` (or `RETIRED`)

Promotion to `OPERATIONAL` is blocked unless `solar_mission_control.verification.promotion_gate.evaluate_promotion_gate` passes on an untouched chronological availability-aware evaluation window.
