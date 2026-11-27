# Risk Methodology

Score-required components: `xray`, `protons`, `solar_wind`, `kp`.
Context-only component: `dst` (displayed with provenance, excluded from observation risk weights).

When all required inputs are `VALID` and within configured freshness thresholds, `observations_only_score` is the weighted combination of component scores, optionally blended with `forecast_component_score` when external forecast feeds are available. Otherwise `score` is `None` (`UNAVAILABLE`).
