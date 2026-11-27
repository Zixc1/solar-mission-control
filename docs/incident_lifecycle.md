# Alert Incident Lifecycle

Alerting operates over persistent incidents (`OPEN -> UPDATED -> ACKNOWLEDGED -> RESOLVED -> EXPIRED`):
- Separates `scientific_severity` from `data_quality_severity`.
- Emits a distinct `assessment_unavailable` incident type when required feeds fail.
- Applies hysteresis (`hysteresis_margin`) to avoid flapping around thresholds.
- Isolates channel formatting and HTTP delivery per channel; failed sends enter audited `alert_dead_letters` with secret-redacted payloads for operator replay.
