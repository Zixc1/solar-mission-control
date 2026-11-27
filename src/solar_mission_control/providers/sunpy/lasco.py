"""SOHO/LASCO coronagraph imagery catalogue."""

from __future__ import annotations

from typing import Dict

LASCO_PRODUCTS: Dict[str, Dict[str, str]] = {
    "lasco_c2": {"url": "https://soho.nascom.nasa.gov/data/realtime/c2/512/latest.jpg", "description": "LASCO C2 inner coronagraph (2-6 Rs)"},
    "lasco_c3": {"url": "https://soho.nascom.nasa.gov/data/realtime/c3/512/latest.jpg", "description": "LASCO C3 outer coronagraph (3.7-30 Rs)"},
}
