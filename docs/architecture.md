# Architecture Overview

Solar Mission Control 6.0 separates **Acquisition**, **Assessment**, **Forecast Issuance**, and **Publication**:

```text
Upstream Providers (NOAA SWPC, NASA DONKI, PSP, SunPy, STEREO, LYRA)
        |
        v
Transport (FetchResult + ContextVar capture + Cache-before-cooldown)
        |
        v
Raw Archive (private/raw_archive/) + Normalized Observation Versions (private/databases/)
        |
        v
Processing & Quality Eligibility + Explicit L1 Source Selection
        |
        v
Risk Engine + Forecast Issuance (archived BEFORE publication) + Experimental Diagnostics
        |
        v
Atomic Publication (published/releases/<ID>/ + published/current.json)
        |
        v
Read-Only API / SSE / Reports / Incident Lifecycle Alerting
```

All `GET` routes read only the published state or archived records and never retrain models or trigger ingestion.
