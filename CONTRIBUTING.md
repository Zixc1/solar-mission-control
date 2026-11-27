# Contributing to Solar Mission Control 6.0

Note: This repository is proprietary software (see [LICENSE](LICENSE)). Contributions are governed by explicit author authorization.

## Engineering Rules

1. **Single Source of Truth**: All application code lives under `src/solar_mission_control/`. Never hand-edit `dist/solar_mission_control.py`; regenerate it with `python tools/build_standalone.py` and validate it with `python tools/validate_distribution.py`.
2. **No Fabricated Provenance**: Never invent `provider_issued_at` or historical availability timestamps for legacy rows (`UNKNOWN_LEGACY`).
3. **No Coerced Zeros**: Missing, stale, or invalid observations and forecasts remain `None` / `NaN` (`UNAVAILABLE`), never `0`, `0%`, or green quiet indicators.
4. **Clock Injection**: Operational logic must read time through `solar_mission_control.core.clock.utcnow()` so deterministic replay and scenario tests remain bit-for-bit reproducible.
5. **Context Isolation**: Async transport capture and acquisition batches use `contextvars.ContextVar`, never global mutable state or thread-locals across coroutines.
6. **Science Context Boundary**: Optional science products (PSP, LYRA, local SunPy Map/TimeSeries) are context-only and must never enter operational risk scoring.
7. **Verification Before Promotion**: Models advance through `Experimental -> Shadow -> Candidate -> Operational` only after passing `verification/promotion_gate.py`.

## Development Workflow

```bash
pytest
python tools/generate_schemas.py --check
python tools/build_standalone.py
python tools/validate_distribution.py
```
