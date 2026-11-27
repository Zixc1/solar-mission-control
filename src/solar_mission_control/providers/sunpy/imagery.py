"""Solar observatory imagery acquisition: SunPy Fido/VSO/JSOC FITS rendering with quicklook fallbacks."""

from __future__ import annotations

import concurrent.futures
import logging
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from solar_mission_control.transport.image_download import download_image

logger = logging.getLogger(__name__)

_IMAGERY_CATALOG: Tuple[Dict[str, Any], ...] = (
    {
        "key": "sdo_aia_193",
        "title": "SDO/AIA 193 A (Corona)",
        "caption": "Fe XII/XXIV (~1.2 MK corona & ~20 MK flare plasma); dark coronal holes drive high-speed streams.",
        "category": "sdo",
        "sunpy_kind": "aia",
        "wavelength": 193,
        "quicklook_urls": ["https://sdo.gsfc.nasa.gov/assets/img/latest/latest_1024_0193.jpg"],
    },
    {
        "key": "sdo_aia_304",
        "title": "SDO/AIA 304 A (Chromosphere)",
        "caption": "He II (~0.05 MK) chromosphere and erupting filaments/prominences.",
        "category": "sdo",
        "sunpy_kind": "aia",
        "wavelength": 304,
        "quicklook_urls": ["https://sdo.gsfc.nasa.gov/assets/img/latest/latest_1024_0304.jpg"],
    },
    {
        "key": "sdo_aia_131",
        "title": "SDO/AIA 131 A (Hot Flare Plasma)",
        "caption": "Fe VIII/XXI (~10 MK) flaring loops corresponding to GOES soft X-ray peaks.",
        "category": "sdo",
        "sunpy_kind": "aia",
        "wavelength": 131,
        "quicklook_urls": ["https://sdo.gsfc.nasa.gov/assets/img/latest/latest_1024_0131.jpg"],
    },
    {
        "key": "sdo_hmi_magnetogram",
        "title": "SDO/HMI Line-of-Sight Magnetogram",
        "caption": "Photospheric magnetic polarity; delta spots and polarity inversion lines drive flare probability.",
        "category": "sdo",
        "sunpy_kind": "hmi_mag",
        "quicklook_urls": [
            "https://sdo.gsfc.nasa.gov/assets/img/latest/latest_1024_HMIBC.jpg",
            "https://soho.nascom.nasa.gov/data/realtime/hmi_mag/512/latest.jpg",
        ],
    },
    {
        "key": "sdo_hmi_continuum",
        "title": "SDO/HMI White-Light Continuum",
        "caption": "Visible solar photosphere showing active sunspot groups.",
        "category": "sdo",
        "sunpy_kind": "hmi_cont",
        "quicklook_urls": [
            "https://sdo.gsfc.nasa.gov/assets/img/latest/latest_1024_HMIIC.jpg",
            "https://soho.nascom.nasa.gov/data/realtime/hmi_igr/512/latest.jpg",
        ],
    },
    {
        "key": "lasco_c2",
        "title": "SOHO/LASCO C2 Coronagraph (2-6 Rs)",
        "caption": "Inner white-light coronagraph showing CME liftoff and halo/partial-halo signatures.",
        "category": "lasco",
        "sunpy_kind": "lasco_c2",
        "quicklook_urls": [
            "https://soho.nascom.nasa.gov/data/realtime/c2/512/latest.jpg",
            "https://services.swpc.noaa.gov/images/animations/lasco-c2/latest.jpg",
        ],
    },
    {
        "key": "lasco_c3",
        "title": "SOHO/LASCO C3 Coronagraph (3.7-30 Rs)",
        "caption": "Outer wide-field coronagraph used for CME propagation & DONKI kinematics fits.",
        "category": "lasco",
        "sunpy_kind": "lasco_c3",
        "quicklook_urls": [
            "https://soho.nascom.nasa.gov/data/realtime/c3/512/latest.jpg",
            "https://services.swpc.noaa.gov/images/animations/lasco-c3/latest.jpg",
        ],
    },
    {
        "key": "stereo_a_cor2",
        "title": "STEREO-A/SECCHI COR2 Beacon",
        "caption": "Off-Sun-Earth-line coronagraph perspective for CME 3D propagation.",
        "category": "stereo",
        "sunpy_kind": "quicklook",
        "quicklook_urls": [
            "https://stereo-ssc.nascom.nasa.gov/beacon/latest_512/ahead_cor2_latest.jpg",
            "https://stereo-ssc.nascom.nasa.gov/beacon/latest_256/ahead_cor2_latest.jpg",
        ],
    },
    {
        "key": "stereo_a_euvi_195",
        "title": "STEREO-A/SECCHI EUVI 195 A Beacon",
        "caption": "Off-Sun-Earth-line extreme ultraviolet disk context.",
        "category": "stereo",
        "sunpy_kind": "quicklook",
        "quicklook_urls": [
            "https://stereo-ssc.nascom.nasa.gov/beacon/latest_512/ahead_euvi_195_latest.jpg",
            "https://stereo-ssc.nascom.nasa.gov/beacon/latest_256/ahead_euvi_195_latest.jpg",
        ],
    },
    {
        "key": "ovation_north",
        "title": "NOAA OVATION Aurora Forecast (North)",
        "caption": "30-minute auroral oval energy deposition nowcast (northern hemisphere).",
        "category": "aurora",
        "sunpy_kind": "quicklook",
        "quicklook_urls": [
            "https://services.swpc.noaa.gov/images/animations/ovation/north/latest.jpg",
            "https://services.swpc.noaa.gov/images/aurora-forecast-northern-hemisphere.jpg",
        ],
    },
    {
        "key": "synoptic_map",
        "title": "NOAA SWPC Solar Synoptic Map",
        "caption": "Active regions, filaments, and coronal holes annotated by SWPC forecasters.",
        "category": "synoptic",
        "sunpy_kind": "quicklook",
        "quicklook_urls": ["https://services.swpc.noaa.gov/images/synoptic-map.jpg"],
    },
)


def _check_sunpy_env() -> Dict[str, Any]:
    info: Dict[str, Any] = {
        "sunpy_available": False,
        "sunpy_version": None,
        "astropy_version": None,
        "fido_available": False,
    }
    try:
        import astropy
        import sunpy
        import sunpy.map  # noqa: F401
        from sunpy.net import Fido  # noqa: F401

        info["sunpy_available"] = True
        info["sunpy_version"] = getattr(sunpy, "__version__", None)
        info["astropy_version"] = getattr(astropy, "__version__", None)
        info["fido_available"] = True
    except Exception:
        pass
    return info


def _latest_fido_slice(result: Any) -> Any:
    """Pick the single latest record from a Fido search response without fetching everything."""
    for block in result or ():
        try:
            length = len(block)
        except TypeError:
            continue
        if length:
            try:
                return block[-1:]
            except Exception:
                continue
    return None


def _render_fits_with_sunpy(
    fits_path: Path,
    dest_png: Path,
    title: str,
    sunpy_kind: str,
) -> Optional[str]:
    """Render a SunPy Map FITS file to a clean high-contrast PNG and return ISO obs time."""
    import matplotlib
    matplotlib.use("Agg", force=True)
    import matplotlib.pyplot as plt
    import astropy.units as u
    import sunpy.map

    smap = sunpy.map.Map(str(fits_path))
    if isinstance(smap, list):
        smap = smap[0]

    observed = smap.date.to_datetime(timezone.utc)
    if observed.tzinfo is None:
        observed = observed.replace(tzinfo=timezone.utc)
    obs_iso = observed.isoformat()

    cmap = None
    if sunpy_kind == "hmi_mag":
        cmap = "hmimag"
    elif sunpy_kind == "hmi_cont":
        cmap = "gray"
    elif sunpy_kind == "lasco_c2":
        cmap = "soholasco2"
    elif sunpy_kind == "lasco_c3":
        cmap = "soholasco3"

    dest_png.parent.mkdir(parents=True, exist_ok=True)
    fig = plt.figure(figsize=(8.0, 8.0), dpi=135, facecolor="#050b14")
    try:
        ax = fig.add_subplot(projection=smap)
        plot_kwargs: Dict[str, Any] = {}
        if cmap is not None:
            plot_kwargs["cmap"] = cmap
        try:
            if sunpy_kind == "hmi_mag":
                smap.plot(axes=ax, **plot_kwargs)
            else:
                smap.plot(axes=ax, clip_interval=(1, 99.8) * u.percent, **plot_kwargs)
        except TypeError:
            smap.plot(axes=ax, **plot_kwargs)

        try:
            smap.draw_limb(axes=ax)
            smap.draw_grid(axes=ax, grid_spacing=15 * u.deg, alpha=0.35)
        except Exception:
            pass

        ax.set_title("")
        try:
            for c in ax.coords:
                c.set_axislabel("")
                c.set_ticks_visible(False)
                c.set_ticklabel_visible(False)
        except Exception:
            ax.set_axis_off()

        ax.text(
            0.02,
            0.98,
            f"{title} [SunPy FITS]",
            transform=ax.transAxes,
            ha="left",
            va="top",
            fontsize=10,
            color="#f8fafc",
            weight="bold",
            bbox=dict(boxstyle="round,pad=0.3", facecolor="#050b14", edgecolor="#38bdf8", alpha=0.8),
        )
        ax.text(
            0.02,
            0.02,
            f"Obs: {observed.strftime('%Y-%m-%d %H:%M:%S UTC')}",
            transform=ax.transAxes,
            ha="left",
            va="bottom",
            fontsize=9,
            color="#e2e8f0",
            bbox=dict(boxstyle="round,pad=0.25", facecolor="#050b14", edgecolor="#64748b", alpha=0.8),
        )
        fig.subplots_adjust(left=0.01, right=0.99, top=0.99, bottom=0.01)
        fig.savefig(str(dest_png), dpi=135, facecolor="#050b14")
        return obs_iso
    finally:
        plt.close(fig)


def _try_sunpy_fido_plate(
    entry: Dict[str, Any],
    dest_png: Path,
    fits_cache_dir: Path,
    *,
    jsoc_email: str = "",
) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """Query VSO/JSOC via SunPy Fido, render latest FITS, and return (obs_iso, source_label, error)."""
    from astropy.time import Time
    import astropy.units as u
    from sunpy.net import Fido, attrs as a

    kind = entry["sunpy_kind"]
    end = Time.now()
    selected = None
    source_label = "SunPy Fido / VSO FITS"

    if kind == "aia":
        res = Fido.search(
            a.Time(end - 3 * u.hour, end),
            a.Instrument("AIA"),
            a.Wavelength(int(entry["wavelength"]) * u.angstrom),
            a.Sample(45 * u.minute),
        )
        if getattr(res, "file_num", 0):
            selected = _latest_fido_slice(res)
    elif kind in ("hmi_mag", "hmi_cont"):
        physobs = a.Physobs.los_magnetic_field if kind == "hmi_mag" else a.Physobs.intensity
        res = Fido.search(
            a.Time(end - 12 * u.hour, end),
            a.Instrument.hmi,
            physobs,
            a.Sample(60 * u.minute),
        )
        if getattr(res, "file_num", 0):
            selected = _latest_fido_slice(res)
        elif jsoc_email:
            series = "hmi.M_45s" if kind == "hmi_mag" else "hmi.Ic_45s"
            res = Fido.search(
                a.Time(end - 6 * u.hour, end),
                a.jsoc.Series(series),
                a.jsoc.Notify(jsoc_email),
            )
            if getattr(res, "file_num", 0):
                selected = _latest_fido_slice(res)
                source_label = f"SunPy Fido / JSOC ({series})"
    elif kind in ("lasco_c2", "lasco_c3"):
        det = "C2" if kind == "lasco_c2" else "C3"
        res = Fido.search(
            a.Time(end - 24 * u.hour, end),
            a.Instrument("LASCO"),
            a.Detector(det),
            a.Sample(60 * u.minute),
        )
        if getattr(res, "file_num", 0):
            selected = _latest_fido_slice(res)

    if selected is None:
        return None, None, "No matching VSO/JSOC FITS records in search window"

    fits_cache_dir.mkdir(parents=True, exist_ok=True)
    fetched = Fido.fetch(selected, path=str(fits_cache_dir / "{file}"), progress=False)
    if not fetched:
        return None, None, "Fido.fetch returned no local FITS file"
    fits_path = Path(str(fetched[0]))
    if not fits_path.is_file():
        return None, None, f"Fetched FITS missing on disk: {fits_path.name}"

    obs_iso = _render_fits_with_sunpy(fits_path, dest_png, entry["title"], kind)
    return obs_iso, source_label, None


def acquire_solar_imagery(
    output_dir: str | Path,
    fits_cache_dir: str | Path,
    *,
    network_enabled: bool = True,
    enable_sunpy: bool = True,
    enable_stereo: bool = True,
    jsoc_email: str = "",
    timeout_seconds: int = 20,
    fido_timeout_seconds: int = 35,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Acquire context-only solar disc, coronagraph, aurora & synoptic imagery plates.

    Strict network/offline safety: returns empty list without touching the network
    when ``network_enabled=False``. Never places FITS files inside ``output_dir``.
    """
    env_info = _check_sunpy_env()
    status: Dict[str, Any] = {
        **env_info,
        "enabled": bool(enable_sunpy),
        "network_enabled": bool(network_enabled),
        "jsoc_email_configured": bool(jsoc_email.strip()),
        "fits_rendered_count": 0,
        "quicklook_count": 0,
        "failed_count": 0,
        "items": [],
    }
    if not network_enabled:
        return [], status

    out_dir = Path(output_dir)
    if out_dir.exists():
        shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    fits_dir = Path(fits_cache_dir)

    acquired: List[Dict[str, Any]] = []
    use_fido = bool(enable_sunpy and env_info["sunpy_available"] and env_info["fido_available"])

    for entry in _IMAGERY_CATALOG:
        key = entry["key"]
        if entry["category"] == "stereo" and not enable_stereo:
            continue

        plate_ok = False
        obs_time: Optional[str] = None
        source_label = ""
        method = ""
        dest_file: Optional[Path] = None
        err_msg: Optional[str] = None

        # 1. Try authentic SunPy Fido VSO/JSOC FITS rendering when applicable
        if use_fido and entry["sunpy_kind"] != "quicklook":
            png_target = out_dir / f"{key}.png"
            try:
                with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                    fut = pool.submit(
                        _try_sunpy_fido_plate,
                        entry,
                        png_target,
                        fits_dir,
                        jsoc_email=jsoc_email.strip(),
                    )
                    obs_time, fido_src, fido_err = fut.result(timeout=fido_timeout_seconds)
                if png_target.is_file() and fido_src:
                    plate_ok = True
                    source_label = fido_src
                    method = "sunpy_fido_fits"
                    dest_file = png_target
                    status["fits_rendered_count"] += 1
                else:
                    err_msg = fido_err or "Fido returned no output"
            except concurrent.futures.TimeoutError:
                err_msg = f"SunPy Fido timed out after {fido_timeout_seconds}s"
            except Exception as exc:
                err_msg = f"{type(exc).__name__}: {exc}"
            if not plate_ok:
                logger.info("SunPy FITS unavailable for %s (%s); trying quicklook fallback", key, err_msg)

        # 2. Fall back to official observatory quicklook imagery with bounded download
        if not plate_ok:
            for url in entry.get("quicklook_urls", []):
                jpg_target = out_dir / f"{key}.jpg"
                dl = download_image(
                    key,
                    url,
                    jpg_target,
                    timeout_seconds=timeout_seconds,
                    network_enabled=True,
                )
                if dl.ok and dl.path is not None and dl.path.is_file():
                    plate_ok = True
                    obs_time = dl.observation_time_utc or datetime.now(timezone.utc).isoformat()
                    source_label = "Official Observatory Quicklook"
                    method = "quicklook_fallback" if entry["sunpy_kind"] != "quicklook" else "quicklook"
                    dest_file = dl.path
                    status["quicklook_count"] += 1
                    err_msg = None
                    break
                err_msg = dl.error or err_msg

        if plate_ok and dest_file is not None:
            acquired.append({
                "key": key,
                "title": entry["title"],
                "caption": entry["caption"],
                "category": entry["category"],
                "source": source_label,
                "method": method,
                "observation_time_utc": obs_time,
                "filename": dest_file.name,
                "staged_path": str(dest_file),
            })
        else:
            status["failed_count"] += 1

        status["items"].append({
            "key": key,
            "title": entry["title"],
            "category": entry["category"],
            "method": method or "unavailable",
            "source": source_label or "Unavailable",
            "observation_time_utc": obs_time,
            "ok": plate_ok,
            "error": None if plate_ok else err_msg,
        })

    return acquired, status
