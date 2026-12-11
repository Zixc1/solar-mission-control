"""SunPy science-context provider package."""

from solar_mission_control.providers.sunpy.aia import AIA_CHANNELS
from solar_mission_control.providers.sunpy.cdaweb import fetch_solo_cdaweb_mag, summarize_solo_mag_dataframe
from solar_mission_control.providers.sunpy.coronagraph_composite import (
    acquire_lasco_c2_running_diff_plate,
    apply_nrgf,
    build_lasco_c2_c3_composite_plate,
)
from solar_mission_control.providers.sunpy.cutout import acquire_aia_ar_cutout_plate, parse_noaa_heliographic_location
from solar_mission_control.providers.sunpy.goes_xrs import compute_goes_xrs_temperature_em, summarize_goes_temp_em_rows
from solar_mission_control.providers.sunpy.hek import query_hek_events, query_hek_summary
from solar_mission_control.providers.sunpy.hmi import HMI_PRODUCTS
from solar_mission_control.providers.sunpy.hmi_reproject import (
    acquire_hmi_reprojection_plates,
    build_ar_postel_header,
    build_hmi_cea_header,
    derotate_maps_carrington_postel,
    find_latest_hmi_magnetogram_fits,
)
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
from solar_mission_control.providers.sunpy.suvi import SUVI_SWPC_QUICKLOOK_URLS, load_suvi_map

__all__ = [
    "AIA_CHANNELS",
    "HAS_SUNPY_MAP",
    "HAS_SUNPY_TIMESERIES",
    "HMI_PRODUCTS",
    "LASCO_PRODUCTS",
    "SUVI_SWPC_QUICKLOOK_URLS",
    "SunPyContextItem",
    "acquire_aia_ar_cutout_plate",
    "acquire_hmi_reprojection_plates",
    "acquire_lasco_c2_running_diff_plate",
    "acquire_sharp_patch_plate",
    "acquire_solar_imagery",
    "apply_nrgf",
    "build_ar_postel_header",
    "build_hmi_cea_header",
    "build_lasco_c2_c3_composite_plate",
    "compute_goes_xrs_temperature_em",
    "derotate_maps_carrington_postel",
    "fetch_solo_cdaweb_mag",
    "find_latest_hmi_magnetogram_fits",
    "load_local_sunpy_context",
    "load_suvi_map",
    "parse_noaa_heliographic_location",
    "query_hek_events",
    "query_hek_summary",
    "select_best_record",
    "summarize_goes_temp_em_rows",
    "summarize_solo_mag_dataframe",
]
