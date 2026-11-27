# Configuration Reference

Configuration merges strictly in ascending precedence:

`defaults < TOML/JSON file < environment variables < CLI flags`

Key invariants enforced at load time (`solar_mission_control.config.validation.validate_config`):
- `risk` component weights must be finite, non-negative, and sum to `1.0`.
- `nowcasting.purge_gap_hours >= max(nowcasting.horizons_hours)`.
- Any non-loopback `service.host` requires a non-empty `SMC_API_TOKEN`.
- Wildcard CORS (`*`) is rejected.
- `private_dir` and `published_dir` must be separate directories, and `private_dir` can never be inside `published_dir`.
