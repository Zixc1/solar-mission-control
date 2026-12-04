"""JSOC SDO/AIA active-region cutout acquisition via a.jsoc.Cutout."""

from __future__ import annotations

import re
import warnings
from datetime import timezone
from pathlib import Path
from typing import Any, Dict, Optional, Sequence, Tuple

from solar_mission_control.providers.sunpy.imagery import _build_fast_parfive_downloader, _fido_file_count, _latest_fido_timestamp

_NOAA_LOC_RE = re.compile(r"^\s*([NS])\s*(\d{1,2})\s*([EW])\s*(\d{1,2})\s*$", re.IGNORECASE)


def parse_noaa_heliographic_location(loc: str) -> Optional[Tuple[float, float]]:
    """Parse NOAA active region location strings like 'S12E34' into (lat_deg, lon_deg)."""
    if not loc:
        return None
    m = _NOAA_LOC_RE.match(str(loc))
    if not m:
        return None
    ns, lat_s, ew, lon_s = m.groups()
    lat = float(lat_s) * (1.0 if ns.upper() == "N" else -1.0)
    # Stonyhurst heliographic longitude: West is positive (+), East is negative (-)
    lon = float(lon_s) * (1.0 if ew.upper() == "W" else -1.0)
    if abs(lat) > 90.0 or abs(lon) > 90.0:
        return None
    return lat, lon


def pick_target_active_region(
    active_regions: Sequence[Dict[str, Any]],
) -> Tuple[Optional[str], float, float]:
    """Select the highest-risk near-disk NOAA active region, or disk center if none."""
    sorted_ars = sorted(
        [r for r in active_regions if isinstance(r, dict)],
        key=lambda r: (
            float(r.get("x_flare_probability") or r.get("x_flare_prob") or 0.0),
            float(r.get("m_flare_probability") or r.get("m_flare_prob") or 0.0),
            float(r.get("area") or 0.0),
        ),
        reverse=True,
    )
    for ar in sorted_ars:
        parsed = parse_noaa_heliographic_location(str(ar.get("location") or ""))
        if parsed is None:
            continue
        lat, lon = parsed
        if abs(lat) <= 75.0 and abs(lon) <= 75.0:
            reg = str(ar.get("region") or "").strip()
            return (f"AR {reg}" if reg else None), lat, lon
    return None, 0.0, 0.0


def _render_cutout_fits(fits_path: Path, dest_png: Path, ar_label: Optional[str], wavelength: int) -> str:
    import matplotlib
    matplotlib.use("Agg", force=True)
    import matplotlib.pyplot as plt
    from astropy.visualization import ImageNormalize, SqrtStretch
    import sunpy.map

    smap = sunpy.map.Map(str(fits_path))
    if isinstance(smap, list):
        smap = smap[0]
    obs = smap.date.to_datetime(timezone.utc)
    if obs.tzinfo is None:
        obs = obs.replace(tzinfo=timezone.utc)

    dest_png.parent.mkdir(parents=True, exist_ok=True)
    fig = plt.figure(figsize=(8.0, 8.0), dpi=135, facecolor="#050b14")
    try:
        ax = fig.add_subplot(projection=smap)
        smap.plot(axes=ax, norm=ImageNormalize(vmin=0, vmax=5e3, stretch=SqrtStretch()))
        ax.set_title("")
        try:
            for c in ax.coords:
                c.set_axislabel("")
                c.set_ticks_visible(False)
                c.set_ticklabel_visible(False)
        except Exception:
            ax.set_axis_off()
        target_str = ar_label or "Disk Center"
        ax.text(
            0.02, 0.98,
            f"AIA {wavelength} A Cutout ({target_str}) [JSOC FITS]",
            transform=ax.transAxes, ha="left", va="top", fontsize=9.5, color="#f8fafc", weight="bold",
            bbox=dict(boxstyle="round,pad=0.3", facecolor="#050b14", edgecolor="#38bdf8", alpha=0.82),
        )
        ax.text(
            0.02, 0.02,
            f"Obs: {obs.strftime('%Y-%m-%d %H:%M:%S UTC')}",
            transform=ax.transAxes, ha="left", va="bottom", fontsize=9, color="#e2e8f0",
            bbox=dict(boxstyle="round,pad=0.25", facecolor="#050b14", edgecolor="#64748b", alpha=0.82),
        )
        fig.subplots_adjust(left=0.02, right=0.98, top=0.98, bottom=0.02)
        fig.savefig(str(dest_png), dpi=135, facecolor="#050b14")
        return obs.isoformat()
    finally:
        plt.close(fig)


def acquire_aia_ar_cutout_plate(
    output_dir: str | Path,
    fits_cache_dir: str | Path,
    *,
    jsoc_email: str,
    active_regions: Sequence[Dict[str, Any]] = (),
    wavelength: int = 171,
) -> Tuple[Optional[Dict[str, Any]], Dict[str, Any]]:
    """Fetch and render a tracked JSOC AIA active-region cutout without slicing."""
    email = jsoc_email.strip()
    if not email:
        return None, {"available": False, "reason": "JSOC_EMAIL not configured"}
    try:
        from astropy.coordinates import SkyCoord  # type: ignore[import-not-found]
        from astropy.time import Time  # type: ignore[import-not-found]
        import astropy.units as u  # type: ignore[import-not-found]
        import sunpy.coordinates  # noqa: F401  # type: ignore[import-not-found]
        from sunpy.coordinates import Helioprojective  # type: ignore[import-not-found]
        from sunpy.net import Fido, attrs as a  # type: ignore[import-not-found]
    except Exception as exc:
        return None, {"available": False, "reason": f"SunPy/astropy unavailable ({type(exc).__name__})"}

    ar_label, lat_deg, lon_deg = pick_target_active_region(active_regions)
    end = Time.now()
    try:
        disc = Fido.search(
            a.Time(end - 96 * u.hour, end),
            a.Wavelength(wavelength * u.angstrom),
            a.Sample(6 * u.hour),
            a.jsoc.Series.aia_lev1_euv_12s,
            a.jsoc.Notify(email),
            a.jsoc.Segment.image,
        )
        if _fido_file_count(disc) == 0:
            return None, {"available": False, "reason": "No aia.lev1_euv_12s records in 96h window"}
        latest_dt = _latest_fido_timestamp(disc)
        if latest_dt is None:
            return None, {"available": False, "reason": "Could not determine latest AIA cutout T_REC"}

        t_lat = Time(latest_dt)
        center_hgs = SkyCoord(
            lon_deg * u.deg,
            lat_deg * u.deg,
            obstime=t_lat,
            observer="earth",
            frame="heliographic_stonyhurst",
        )
        center_hpc = center_hgs.transform_to(Helioprojective(observer="earth", obstime=t_lat))
        half_arcsec = 250.0
        bottom_left = SkyCoord(
            center_hpc.Tx - half_arcsec * u.arcsec,
            center_hpc.Ty - half_arcsec * u.arcsec,
            obstime=t_lat,
            observer="earth",
            frame="helioprojective",
        )
        top_right = SkyCoord(
            center_hpc.Tx + half_arcsec * u.arcsec,
            center_hpc.Ty + half_arcsec * u.arcsec,
            obstime=t_lat,
            observer="earth",
            frame="helioprojective",
        )
        cutout = a.jsoc.Cutout(bottom_left, top_right=top_right, tracking=True)
        narrow = Fido.search(
            a.Time(t_lat - 10 * u.second, t_lat + 10 * u.second),
            a.Wavelength(wavelength * u.angstrom),
            a.jsoc.Series.aia_lev1_euv_12s,
            a.jsoc.Notify(email),
            a.jsoc.Segment.image,
            cutout,
        )
        if not (1 <= _fido_file_count(narrow) <= 2):
            return None, {"available": False, "reason": "AIA cutout narrow re-query returned ambiguous count"}

        fits_dir = Path(fits_cache_dir) / "cutout"
        fits_dir.mkdir(parents=True, exist_ok=True)
        dl = _build_fast_parfive_downloader(total_s=45.0, connect_s=10.0)
        fetch_kw: Dict[str, Any] = {"path": str(fits_dir / "{file}"), "progress": False}
        if dl is not None:
            fetch_kw["downloader"] = dl
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", message=".*not the main thread.*", module="parfive.*")
            fetched = Fido.fetch(narrow, **fetch_kw)
        if not fetched:
            return None, {"available": False, "reason": "AIA cutout Fido.fetch returned no file"}

        dest_png = Path(output_dir) / "sdo_aia_ar_cutout.png"
        obs_iso = _render_cutout_fits(Path(str(fetched[0])), dest_png, ar_label, wavelength)
        target_str = ar_label or "Disk Center"
        plate = {
            "key": "sdo_aia_ar_cutout",
            "title": f"SDO/AIA {wavelength} A Active-Region Cutout ({target_str})",
            "filename": "sdo_aia_ar_cutout.png",
            "staged_path": str(dest_png),
            "relative_path": "images/sdo_aia_ar_cutout.png",
            "category": "sdo",
            "section": "imagery",
            "caption": "500x500 arcsec JSOC cutout centered on the highest-risk active region.",
            "source": "SunPy Fido / JSOC Cutout (aia.lev1_euv_12s)",
            "observation_time_utc": obs_iso,
            "context_only": True,
            "method": "sunpy_jsoc_cutout",
        }
        return plate, {"available": True, "target": target_str, "lat_deg": lat_deg, "lon_deg": lon_deg, "observation_time_utc": obs_iso}
    except Exception as exc:
        return None, {"available": False, "reason": f"{type(exc).__name__}: {exc}"}
