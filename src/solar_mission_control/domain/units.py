"""Explicit physical units and coordinate frame definitions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict


@dataclass(frozen=True)
class QuantitySpec:
    unit: str
    coordinate_frame: str
    description: str


MEASUREMENT_SPECS: Dict[str, QuantitySpec] = {
    "xray_flux_short": QuantitySpec("W/m^2", "GOES_XRS_0.05_0.4nm", "GOES short-wavelength X-ray flux"),
    "xray_flux_long": QuantitySpec("W/m^2", "GOES_XRS_0.1_0.8nm", "GOES long-wavelength X-ray flux"),
    "proton_flux_10mev": QuantitySpec("pfu", "GEO_GOES_SGPS", "Integral proton flux >=10 MeV"),
    "proton_flux_50mev": QuantitySpec("pfu", "GEO_GOES_SGPS", "Integral proton flux >=50 MeV"),
    "proton_flux_100mev": QuantitySpec("pfu", "GEO_GOES_SGPS", "Integral proton flux >=100 MeV"),
    "solar_wind_speed": QuantitySpec("km/s", "GSE", "Bulk solar wind proton speed at L1"),
    "solar_wind_density": QuantitySpec("cm^-3", "GSE", "Solar wind proton number density at L1"),
    "solar_wind_temperature": QuantitySpec("K", "GSE", "Solar wind proton kinetic temperature at L1"),
    "imf_bz": QuantitySpec("nT", "GSM", "Interplanetary magnetic field north-south component"),
    "imf_by": QuantitySpec("nT", "GSM", "Interplanetary magnetic field duskward component"),
    "imf_bt": QuantitySpec("nT", "GSM", "Total interplanetary magnetic field magnitude"),
    "kp_index": QuantitySpec("dimensionless_0_9", "PLANETARY_3H", "Planetary Kp geomagnetic index"),
    "dst_index": QuantitySpec("nT", "KYOTO_RING_CURRENT", "Disturbance storm time index"),
    "f107_flux": QuantitySpec("sfu", "1AU_ADJUSTED", "10.7 cm solar radio flux"),
    "cme_speed": QuantitySpec("km/s", "HELIOCENTRIC", "CME radial/projected propagation speed"),
    "psp_br_rtn": QuantitySpec("nT", "RTN", "Parker Solar Probe radial magnetic field component"),
}

UNITS_BY_PRODUCT: Dict[str, Dict[str, str]] = {
    "solar_wind": {
        "speed": "km/s",
        "density": "cm^-3",
        "temperature": "K",
        "bz": "nT",
        "by": "nT",
        "bt": "nT",
    },
    "xray": {"flux_short": "W/m^2", "flux_long": "W/m^2"},
    "protons": {"flux_10mev": "pfu", "flux_50mev": "pfu", "flux_100mev": "pfu"},
    "kp": {"kp": "dimensionless_0_9"},
    "dst": {"dst": "nT"},
}
