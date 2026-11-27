"""SunPy science-context provider package."""

from solar_mission_control.providers.sunpy.aia import AIA_CHANNELS
from solar_mission_control.providers.sunpy.hek import query_hek_events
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

__all__ = [
    "AIA_CHANNELS",
    "HAS_SUNPY_MAP",
    "HAS_SUNPY_TIMESERIES",
    "HMI_PRODUCTS",
    "LASCO_PRODUCTS",
    "SunPyContextItem",
    "acquire_solar_imagery",
    "load_local_sunpy_context",
    "query_hek_events",
    "select_best_record",
]
