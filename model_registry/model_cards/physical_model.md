# Model Card — Physical Ring-Current Model (Burton / O'Brien-McPherron)

- **Model ID**: `smc_physical_dst`
- **Family**: Analytical solar-wind-driven ring current differential equation
- **Inputs**: Current Kyoto/SWPC Dst (`nT`), L1 convection electric field `Ey = -v * Bz * 1e-3` (`mV/m`), dynamic pressure `Pdyn` (`nPa`).
- **Outputs**: Multi-horizon hourly Dst point estimate (`dst:hourly_point_estimate`).
- **Known Limitations**: Does not resolve ring-current asymmetry or substorm injections; sensitive to L1 propagation delay uncertainty during fast ICME sheaths.
