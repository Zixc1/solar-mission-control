"""SDO/HMI magnetogram & continuum imagery catalogue."""

from __future__ import annotations

from typing import Dict

HMI_PRODUCTS: Dict[str, Dict[str, str]] = {
    "hmi_magnetogram": {"url": "https://sdo.gsfc.nasa.gov/assets/img/latest/latest_1024_HMIBC.jpg", "description": "Line-of-sight photospheric magnetogram"},
    "hmi_continuum": {"url": "https://sdo.gsfc.nasa.gov/assets/img/latest/latest_1024_HMIIC.jpg", "description": "Intensitygram sunspot groups"},
}
