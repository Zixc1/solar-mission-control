"""SunPy science-context provider package."""

from solar_mission_control.providers.sunpy.aia import AIA_CHANNELS
from solar_mission_control.providers.sunpy.cdaweb import fetch_solo_cdaweb_mag, summarize_solo_mag_dataframe
from solar_mission_control.providers.sunpy.cutout import acquire_aia_ar_cutout_plate, parse_noaa_heliographic_location
from solar_mission_control.providers.sunpy.hek import query_hek_events, query_hek_summary
from solar_mission_control.providers.sunpy.hmi import HMI_PRODUCTS
from solar_mission_control.providers.sunpy.imagery import acquire_solar_imagery
from solar_mission_control.providers.sunpy.lasco import LASCO_PRODUCTS
from solar_mission_control.providers.sunpy.record_selection import (
    HAS_SUNPY_MAP,
    HAS_SUNPY_TIMESERIES,
    SunPyContextItem,
    load_local_sunpy_context,
    select_best_record,
)
from solar_mission_control.providers.sunpy.sharp import acquire_sharp_patch_plate

__all__ = [
    "AIA_CHANNELS",
    "HAS_SUNPY_MAP",
    "HAS_SUNPY_TIMESERIES",
    "HMI_PRODUCTS",
    "LASCO_PRODUCTS",
    "SunPyContextItem",
    "acquire_aia_ar_cutout_plate",
    "acquire_sharp_patch_plate",
    "acquire_solar_imagery",
    "fetch_solo_cdaweb_mag",
    "load_local_sunpy_context",
    "parse_noaa_heliographic_location",
    "query_hek_events",
    "query_hek_summary",
    "select_best_record",
    "summarize_solo_mag_dataframe",
]
