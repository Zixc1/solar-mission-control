"""Science package exports."""

from solar_mission_control.science.auroral_screening import AuroralScreening, estimate_auroral_boundary
from solar_mission_control.science.cme_geometry_screening import CMEGeometryScreening, screen_cme_geometry
from solar_mission_control.science.cme_transit import dbm_radius_au, dbm_transit_hours
from solar_mission_control.science.cme_uncertainty import estimate_cme_arrival_uncertainty
from solar_mission_control.science.coupling import (
    compute_magnetosphere_coupling,
    dawn_dusk_electric_field_mv_m,
    dynamic_pressure_npa,
    imf_clock_angle,
    newell_coupling,
)
from solar_mission_control.science.egypt_geoelectric import (
    EGYPT_CONDUCTIVITY_PROVINCES,
    acquire_egypt_geoelectric_plate,
    assess_egypt_geoelectric,
    compute_1d_geoelectric_timeseries,
    render_egypt_geoelectric_plate,
    wait_1d_impedance,
)
from solar_mission_control.science.historical_analogs import (
    find_nearest_storm_analog,
    find_storm_analogs,
    load_historical_storms,
)
from solar_mission_control.science.huxt_model import HUXT_CREDITS, ConeCME, run_huxt_solar_wind
from solar_mission_control.science.magnetopause import MagnetopauseResult, shue_magnetopause_standoff
from solar_mission_control.science.operational_context import (
    build_active_region_disc_data,
    build_forecast_vs_observed_audit,
    build_operational_read,
    compute_moon_phase,
    parse_heliographic_location,
    summarize_geo_electrons,
    summarize_quiet_day_context,
)
from solar_mission_control.science.physics_nowcast import build_physics_nowcast_advisory, propagate_l1_to_earth
from solar_mission_control.science.shock_analysis import ShockDetection, detect_interplanetary_shock, magnetic_coplanarity
from solar_mission_control.science.solar_mach import (
    SOLAR_MACH_CREDITS,
    compute_solar_mach_connectivity,
    parker_spiral_footpoint_deg,
)

__all__ = [
    "AuroralScreening",
    "CMEGeometryScreening",
    "ConeCME",
    "EGYPT_CONDUCTIVITY_PROVINCES",
    "HUXT_CREDITS",
    "SOLAR_MACH_CREDITS",
    "MagnetopauseResult",
    "ShockDetection",
    "acquire_egypt_geoelectric_plate",
    "assess_egypt_geoelectric",
    "build_active_region_disc_data",
    "build_forecast_vs_observed_audit",
    "build_operational_read",
    "build_physics_nowcast_advisory",
    "compute_moon_phase",
    "parse_heliographic_location",
    "propagate_l1_to_earth",
    "summarize_geo_electrons",
    "summarize_quiet_day_context",
    "compute_1d_geoelectric_timeseries",
    "compute_magnetosphere_coupling",
    "compute_solar_mach_connectivity",
    "dawn_dusk_electric_field_mv_m",
    "dbm_radius_au",
    "dbm_transit_hours",
    "detect_interplanetary_shock",
    "dynamic_pressure_npa",
    "estimate_auroral_boundary",
    "estimate_cme_arrival_uncertainty",
    "find_nearest_storm_analog",
    "find_storm_analogs",
    "imf_clock_angle",
    "load_historical_storms",
    "magnetic_coplanarity",
    "newell_coupling",
    "parker_spiral_footpoint_deg",
    "render_egypt_geoelectric_plate",
    "run_huxt_solar_wind",
    "screen_cme_geometry",
    "shue_magnetopause_standoff",
    "wait_1d_impedance",
]
