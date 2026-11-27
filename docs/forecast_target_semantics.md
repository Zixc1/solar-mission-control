# Forecast Target Semantics

Different indices obey distinct temporal target semantics and are never treated as interchangeable:
- **Dst nowcasts**: `dst:hourly_point_estimate` for `[target_start, target_start + 1h)`.
- **NOAA / 3-hour Planetary Kp**: `kp:three_hour_interval` aligned to canonical UTC bins (`00–03`, `03–06`, ...).
- **Ensemble spread**: Explicitly labeled `member_disagreement_diagnostic_only` and kept separate from calibrated split-conformal intervals and L1 input sensitivity bounds.
