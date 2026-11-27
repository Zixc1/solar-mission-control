"""Parker Solar Probe (PSP) science-context dataset catalogue (never used in operational risk)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Tuple


@dataclass(frozen=True)
class PSPDatasetSpec:
    key: str
    instrument: str
    pyspedas_loader: str
    datatypes: Tuple[str, ...]
    cdaweb_dataset: str
    default_lag_days: int
    coordinate_frame: str
    units: str


PSP_CATALOGUE: Dict[str, PSPDatasetSpec] = {
    "fields_mag_rtn": PSPDatasetSpec(
        key="fields_mag_rtn",
        instrument="FIELDS",
        pyspedas_loader="fields",
        datatypes=("mag_rtn_1min", "mag_rtn_4_per_cycle"),
        cdaweb_dataset="PSP_FLD_L2_MAG_RTN_1MIN",
        default_lag_days=60,
        coordinate_frame="RTN",
        units="nT",
    ),
    "sweap_spi": PSPDatasetSpec(
        key="sweap_spi",
        instrument="SWEAP",
        pyspedas_loader="spi",
        datatypes=("sf00_l3_mom", "sf0a_l3_mom", "sf00_l2_8dx32ex8a"),
        cdaweb_dataset="PSP_SWP_SPI_SF00_L3_MOM",
        default_lag_days=60,
        coordinate_frame="RTN",
        units="km/s",
    ),
    "isois_epihi": PSPDatasetSpec(
        key="isois_epihi",
        instrument="ISOIS/EPI-Hi",
        pyspedas_loader="epi_hi",
        datatypes=("let1_rates1h", "het_rates1h"),
        cdaweb_dataset="PSP_ISOIS-EPIHI_L2-LET1-RATES3600",
        default_lag_days=45,
        coordinate_frame="INSTRUMENT",
        units="counts/s",
    ),
}
