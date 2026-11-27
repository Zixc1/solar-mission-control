# Deterministic Replay & Outage Simulation

```bash
smc replay --at 2026-05-10T12:00:00Z --policy as_known_then
smc replay --at 2026-05-10T12:00:00Z --policy final_revised_truth
smc replay --run-id <RUN_ID>
smc simulate --scenario donki_outage
```

`ReplayEngine` copies the SQLite archive into an isolated temp workspace, pins `fixed_clock(at)`, blocks outbound `requests`, and returns canonical `assessment` + `assessment_hash` separate from `execution` metadata. `final_revised_truth` is explicitly flagged `retrospective_analysis: true`.
