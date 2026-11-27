"""Science package exports."""

from solar_mission_control.science.auroral_screening import AuroralScreening, estimate_auroral_boundary
from solar_mission_control.science.cme_geometry_screening import CMEGeometryScreening, screen_cme_geometry
from solar_mission_control.science.cme_transit import dbm_transit_hours
from solar_mission_control.science.cme_uncertainty import estimate_cme_arrival_uncertainty
from solar_mission_control.science.coupling import (
    dawn_dusk_electric_field_mv_m,
    dynamic_pressure_npa,
    imf_clock_angle,
    newell_coupling,
)
from solar_mission_control.science.historical_analogs import find_nearest_storm_analog, load_historical_storms
from solar_mission_control.science.magnetopause import MagnetopauseResult, shue_magnetopause_standoff
from solar_mission_control.science.shock_analysis import ShockDetection, detect_interplanetary_shock

__all__ = [
    "AuroralScreening",
    "CMEGeometryScreening",
    "MagnetopauseResult",
    "ShockDetection",
    "dawn_dusk_electric_field_mv_m",
    "dbm_transit_hours",
    "detect_interplanetary_shock",
    "dynamic_pressure_npa",
    "estimate_auroral_boundary",
    "estimate_cme_arrival_uncertainty",
    "find_nearest_storm_analog",
    "imf_clock_angle",
    "load_historical_storms",
    "newell_coupling",
    "screen_cme_geometry",
    "shue_magnetopause_standoff",
]
