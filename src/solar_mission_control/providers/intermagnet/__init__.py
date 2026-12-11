"""INTERMAGNET BGS GIN HAPI 3.1 magnetometer provider."""

from solar_mission_control.providers.intermagnet.hapi import (
    INTERMAGNET_HAPI_BASE,
    REGIONAL_MAG_PRIORITY,
    fetch_regional_magnetometer,
    parse_hapi_xyz_csv,
    parse_iaga2002_text,
)

__all__ = [
    "INTERMAGNET_HAPI_BASE",
    "REGIONAL_MAG_PRIORITY",
    "fetch_regional_magnetometer",
    "parse_hapi_xyz_csv",
    "parse_iaga2002_text",
]
