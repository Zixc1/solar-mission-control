# L1 Source Selection Policy

Live observation risk and operational nowcasting separate their L1 selection contracts:
- **Live Observation Risk (`observation_policy = swpc_active`)**: Uses the SWPC-flagged active L1 spacecraft (`active = True`), falling back cleanly only when absent.
- **Operational Nowcasting (`nowcast_policy = fleet_recommended`)**: Propagates `recommended_source -> active_source -> freshest_eligible` from `L1FleetValidator` and records both `selected_l1_source` and `selection_reason` in `ForecastIssuance` and API responses.
