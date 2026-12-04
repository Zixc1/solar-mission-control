"""GOES-R SUVI EUV imagery and L1b/L2 FITS/netCDF despiking adapter (context-only)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict

SUVI_SWPC_QUICKLOOK_URLS: Dict[int, str] = {
    195: "https://services.swpc.noaa.gov/images/animations/suvi/primary/195/latest.png",
    304: "https://services.swpc.noaa.gov/images/animations/suvi/primary/304/latest.png",
}


def load_suvi_map(file_path: str | Path, *, despike: bool = True, filter_width: int = 7) -> Any:
    """Load a GOES-R SUVI L1b/L2 FITS or netCDF file into a SunPy Map, despiking L1b if possible."""
    path_str = str(file_path)
    if despike:
        try:
            from sunkit_instruments import suvi as sunkit_suvi  # type: ignore[import-not-found]

            return sunkit_suvi.despike_l1b_file(path_str, filter_width=filter_width)
        except Exception:
            pass
    try:
        from sunkit_instruments import suvi as sunkit_suvi  # type: ignore[import-not-found]

        return sunkit_suvi.files_to_map([path_str])
    except Exception:
        import sunpy.map  # type: ignore[import-not-found]

        smap = sunpy.map.Map(path_str)
        return smap[0] if isinstance(smap, list) else smap


def load_suvi_response_summary(wavelength: int = 195, *, spacecraft: int = 16) -> Dict[str, Any]:
    """Return a JSON-safe GOES-R SUVI instrument response summary via sunkit_instruments.suvi."""
    try:
        import astropy.units as u  # type: ignore[import-not-found]
        from sunkit_instruments import suvi as sunkit_suvi  # type: ignore[import-not-found]
    except Exception as exc:
        return {
            "available": False,
            "reason": f"sunkit_instruments not installed ({type(exc).__name__})",
        }

    try:
        resp = sunkit_suvi.get_response(
            int(wavelength) * u.angstrom,
            spacecraft=int(spacecraft),
        )
        return {
            "available": True,
            "spacecraft": int(spacecraft),
            "wavelength_angstrom": int(wavelength),
            "keys": sorted(str(k) for k in getattr(resp, "keys", lambda: ())()),
        }
    except Exception as exc:
        return {
            "available": False,
            "reason": f"{type(exc).__name__}: {exc}",
        }
