# Solar Mission Control 6.0 — Reproducible Operations

> **Every displayed value has provenance, every forecast can be replayed, and every operational decision clearly distinguishes known, uncertain, stale, and unavailable information.**

**Author:** Ahmed.A.E (`ahmed.abdo@science.tanta.edu.eg`)  
**License:** Proprietary — see [LICENSE](LICENSE).

## Core Capabilities

- **Provenance-First Telemetry**: Separates Transport (`FetchResult`), Product validation (`ProductResult`), Observation (`Measurement` with units, coordinate frame, `observation_time`, `retrieved_at`, `provider_issued_at`, `quality_flags`, and `payload_hash`), and Risk Assessment layers. Never fabricates upstream timestamps or coerces missing channels to zero.
- **Deterministic Offline Replay & Outage Simulation**:
  ```bash
  smc replay --run-id RUN_ID
  smc replay --at 2026-05-10T12:00:00Z --policy as_known_then
  smc replay --at 2026-05-10T12:00:00Z --policy final_revised_truth
  smc simulate --scenario donki_outage
  smc simulate --scenario l1_source_switch
  ```
- **Separated Acquisition, Assessment, Issuance, and Publication**: Background acquisition archives raw payloads and normalized observation versions; assessment computes outage-safe risk and archives reproducible forecasts (`configuration_hash`, `input_snapshot_id`, `target_semantics`); publication atomically updates `smc-runtime/published/current.json`; HTTP `GET` routes strictly serve published state without retraining.
- **Verification Release Gates**: Enforces `Experimental -> Shadow -> Candidate -> Operational` promotion with availability-aware chronological splits, persistence comparison, storm/quiet breakdowns, conformal coverage and interval width, and explicit Kp target interval semantics.
- **Incident-Lifecycle Alerting**: Manages `OPEN -> UPDATED -> ACKNOWLEDGED -> RESOLVED` incidents with hysteresis, separate scientific vs. data-quality severity, distinct `assessment_unavailable` incidents, independent per-channel delivery, recovery notices, and audited dead-letter replay.
- **Two Deployment Profiles + Single-File Standalone Build**:
  - **Standalone**: CLI, Google Colab (`notebooks/SolarMissionControl_Colab.ipynb`), local reports, loopback dashboard, plus generated single-file bundle (`dist/solar_mission_control.py` built by `tools/build_standalone.py`).
  - **Service**: Authenticated read-only API, reverse-proxy ready, explicit public/private artifact policy, SSE live updates, Prometheus `/metrics`.

## Quick Start

```bash
# Run verification tests
pytest

# Run an offline outage scenario simulation
python -m solar_mission_control simulate --scenario donki_outage

# Run a single acquisition + assessment + publication cycle
python -m solar_mission_control quick --no-psp --no-lyra

# Build and validate the single-file standalone distribution (Colab / portable)
python tools/build_standalone.py
python tools/validate_distribution.py
```

See [docs/architecture.md](docs/architecture.md) and [docs/migration_from_v58.md](docs/migration_from_v58.md) for full documentation.
