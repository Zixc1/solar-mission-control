"""SDO/AIA solar EUV imagery metadata and context loader."""

from __future__ import annotations

from typing import Dict

AIA_CHANNELS: Dict[str, Dict[str, str]] = {
    "aia_193": {"wavelength": "193 A", "url": "https://sdo.gsfc.nasa.gov/assets/img/latest/latest_1024_0193.jpg", "description": "Corona & hot flare plasma"},
    "aia_304": {"wavelength": "304 A", "url": "https://sdo.gsfc.nasa.gov/assets/img/latest/latest_1024_0304.jpg", "description": "Chromosphere & filaments"},
    "aia_131": {"wavelength": "131 A", "url": "https://sdo.gsfc.nasa.gov/assets/img/latest/latest_1024_0131.jpg", "description": "Flaring regions (~10 MK)"},
}
