"""Solar observatory imagery acquisition: SunPy Fido/VSO/JSOC FITS rendering with quicklook fallbacks."""

from __future__ import annotations

import concurrent.futures
import contextlib
import logging
import shutil
import threading
import warnings
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple

from solar_mission_control.processing.timestamps import parse_utc_timestamp
from solar_mission_control.providers.stereo.geometry import estimate_stereo_a_separation_deg
from solar_mission_control.providers.sunpy.suvi import SUVI_SWPC_QUICKLOOK_URLS
from solar_mission_control.transport.image_download import download_image

logger = logging.getLogger(__name__)


def run_with_hard_timeout(
    fn: Callable[..., Any],
    timeout_seconds: float,
    /,
    *args: Any,
    **kwargs: Any,
) -> Any:
    """Execute ``fn`` in a daemon thread so a stalled socket never blocks shutdown on timeout."""
    outcome: List[Tuple[bool, Any]] = []

    def _runner() -> None:
        try:
            outcome.append((True, fn(*args, **kwargs)))
        except BaseException as exc:  # noqa: BLE001
            outcome.append((False, exc))

    t = threading.Thread(target=_runner, daemon=True)
    t.start()
    t.join(timeout=max(0.05, float(timeout_seconds)))
    if t.is_alive():
        raise concurrent.futures.TimeoutError(f"Timed out after {timeout_seconds}s")
    if not outcome:
        raise RuntimeError("Worker thread exited without result")
    ok, payload = outcome[0]
    if ok:
        return payload
    raise payload


def _build_fast_parfive_downloader(total_s: float = 35.0, connect_s: float = 10.0) -> Any:
    """Create a parfive Downloader with short TCP connect/read timeouts for dead mirrors."""
    try:
        import aiohttp  # type: ignore[import-not-found]
        import parfive  # type: ignore[import-not-found]
        from parfive.config import SessionConfig  # type: ignore[import-not-found]

        timeouts = aiohttp.ClientTimeout(total=total_s, sock_connect=connect_s, sock_read=20.0)
        cfg = SessionConfig(timeouts=timeouts)
        return parfive.Downloader(max_conn=1, progress=False, config=cfg)
    except Exception:
        return None

DEFAULT_SUNPY_MAX_AGE_HOURS = 24.0
_HELIOVIEWER_DEFAULT_JP2_URL = "https://api.helioviewer.org/v2/getJP2Image/"
_ROB_SWHV_JP2_URL = "https://api.swhv.oma.be/hv_docpage/v2/getJP2Image/"
_HELIOVIEWER_JP2_URLS: Dict[str, Tuple[str, ...]] = {
    "solo_eui": (_ROB_SWHV_JP2_URL, _HELIOVIEWER_DEFAULT_JP2_URL),
    "solo_eui_fsi174": (_ROB_SWHV_JP2_URL, _HELIOVIEWER_DEFAULT_JP2_URL),
    "solo_eui_fsi304": (_ROB_SWHV_JP2_URL, _HELIOVIEWER_DEFAULT_JP2_URL),
}

_HELIOVIEWER_SOURCE_IDS: Dict[str, int] = {
    "lasco_c2": 4,
    "lasco_c3": 5,
    "solo_eui_fsi174": 84,
    "solo_eui_fsi304": 85,
}


def _obs_age_hours(obs_iso: Optional[str], ref_dt: datetime) -> Optional[float]:
    """Return observation age in hours relative to ``ref_dt``, or None if unparseable."""
    dt = parse_utc_timestamp(obs_iso)
    if dt is None:
        return None
    return (ref_dt - dt).total_seconds() / 3600.0

_IMAGERY_CATALOG: Tuple[Dict[str, Any], ...] = (
    {
        "key": "sdo_aia_193",
        "title": "SDO/AIA 193 A (Corona)",
        "caption": "Fe XII/XXIV (~1.2 MK corona & ~20 MK flare plasma); dark coronal holes drive high-speed streams.",
        "category": "sdo",
        "sunpy_kind": "aia",
        "wavelength": 193,
        "quicklook_urls": [
            "https://sdo.gsfc.nasa.gov/assets/img/latest/latest_1024_0193.jpg",
            "https://sdo.gsfc.nasa.gov/assets/img/latest/latest_512_0193.jpg",
            "https://sdo.gsfc.nasa.gov/assets/img/latest/latest_2048_0193.jpg",
        ],
    },
    {
        "key": "sdo_aia_171",
        "title": "SDO/AIA 171 A (Quiet Corona & Loops)",
        "caption": "Fe IX (~0.6 MK) quiet coronal magnetic loops and active-region arches.",
        "category": "sdo",
        "sunpy_kind": "aia",
        "wavelength": 171,
        "quicklook_urls": [
            "https://sdo.gsfc.nasa.gov/assets/img/latest/latest_1024_0171.jpg",
            "https://sdo.gsfc.nasa.gov/assets/img/latest/latest_512_0171.jpg",
            "https://sdo.gsfc.nasa.gov/assets/img/latest/latest_2048_0171.jpg",
        ],
    },
    {
        "key": "sdo_aia_304",
        "title": "SDO/AIA 304 A (Chromosphere)",
        "caption": "He II (~0.05 MK) chromosphere and erupting filaments/prominences.",
        "category": "sdo",
        "sunpy_kind": "aia",
        "wavelength": 304,
        "quicklook_urls": [
            "https://sdo.gsfc.nasa.gov/assets/img/latest/latest_1024_0304.jpg",
            "https://sdo.gsfc.nasa.gov/assets/img/latest/latest_512_0304.jpg",
            "https://sdo.gsfc.nasa.gov/assets/img/latest/latest_2048_0304.jpg",
        ],
    },
    {
        "key": "sdo_aia_131",
        "title": "SDO/AIA 131 A (Hot Flare Plasma)",
        "caption": "Fe VIII/XXI (~10 MK) flaring loops corresponding to GOES soft X-ray peaks.",
        "category": "sdo",
        "sunpy_kind": "aia",
        "wavelength": 131,
        "quicklook_urls": [
            "https://sdo.gsfc.nasa.gov/assets/img/latest/latest_1024_0131.jpg",
            "https://sdo.gsfc.nasa.gov/assets/img/latest/latest_512_0131.jpg",
            "https://sdo.gsfc.nasa.gov/assets/img/latest/latest_2048_0131.jpg",
        ],
    },
    {
        "key": "sdo_hmi_magnetogram",
        "title": "SDO/HMI Line-of-Sight Magnetogram",
        "caption": "Photospheric magnetic polarity; delta spots and polarity inversion lines drive flare probability.",
        "category": "sdo",
        "sunpy_kind": "hmi_mag",
        "quicklook_urls": [
            "https://sdo.gsfc.nasa.gov/assets/img/latest/latest_1024_HMIBC.jpg",
            "https://sdo.gsfc.nasa.gov/assets/img/latest/latest_512_HMIBC.jpg",
            "https://sdo.gsfc.nasa.gov/assets/img/latest/latest_1024_HMIB.jpg",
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
            "https://sdo.gsfc.nasa.gov/assets/img/latest/latest_512_HMIIC.jpg",
            "https://sdo.gsfc.nasa.gov/assets/img/latest/latest_1024_HMII.jpg",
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
            "https://soho.nascom.nasa.gov/data/realtime/c2/1024/latest.jpg",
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
            "https://soho.nascom.nasa.gov/data/realtime/c3/1024/latest.jpg",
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
    {
        "key": "suvi_195",
        "title": "GOES-R/SUVI 195 A (Corona & Flares)",
        "caption": "NOAA GOES-R Solar Ultraviolet Imager 195 A Fe XII/XXIV corona & flare context.",
        "category": "suvi",
        "sunpy_kind": "quicklook",
        "quicklook_urls": [SUVI_SWPC_QUICKLOOK_URLS[195]],
    },
    {
        "key": "suvi_304",
        "title": "GOES-R/SUVI 304 A (Chromosphere & Filaments)",
        "caption": "NOAA GOES-R Solar Ultraviolet Imager 304 A He II chromosphere & erupting filaments.",
        "category": "suvi",
        "sunpy_kind": "quicklook",
        "quicklook_urls": [SUVI_SWPC_QUICKLOOK_URLS[304]],
    },
    {
        "key": "solo_eui_fsi174",
        "title": "Solar Orbiter / EUI FSI 174 A",
        "caption": "Off-Sun-Earth-line Fe IX/X (~1 MK) full-sun EUV corona via SOAR/VSO (context-only, downlink latency).",
        "category": "solo",
        "sunpy_kind": "solo_eui",
        "wavelength_nm": 17.4,
        "soar_product": "eui-fsi174-image",
        "quicklook_urls": [
            "https://api.swhv.oma.be/hv_docpage/v2/takeScreenshot/?date=2099-01-01T00:00:00Z&imageScale=4.44&layers=[SOLO,EUI,FSI,174,1,100]&x0=0&y0=0&width=760&height=768&eventLabels=false&display=true",
        ],
    },
    {
        "key": "solo_eui_fsi304",
        "title": "Solar Orbiter / EUI FSI 304 A",
        "caption": "Off-Sun-Earth-line He II (~0.05 MK) chromosphere via SOAR/VSO (context-only, downlink latency).",
        "category": "solo",
        "sunpy_kind": "solo_eui",
        "wavelength_nm": 30.4,
        "soar_product": "eui-fsi304-image",
        "quicklook_urls": [
            "https://api.swhv.oma.be/hv_docpage/v2/takeScreenshot/?date=2099-01-01T00:00:00Z&imageScale=4.44&layers=[SOLO,EUI,FSI,304,1,100]&x0=0&y0=0&width=760&height=768&eventLabels=false&display=true",
        ],
    },
    {
        "key": "goes_ccor1",
        "title": "GOES-19/CCOR-1 Operational Coronagraph",
        "caption": "NOAA GOES-19 Compact Coronagraph (3-22 Rs) operational CME monitoring from GEO.",
        "category": "lasco",
        "sunpy_kind": "quicklook",
        "quicklook_urls": [
            "https://services.swpc.noaa.gov/images/animations/ccor1/latest.jpg",
        ],
    },
    {
        "key": "ovation_south",
        "title": "NOAA OVATION Aurora Forecast (South)",
        "caption": "30-minute auroral oval energy deposition nowcast (southern hemisphere).",
        "category": "aurora",
        "sunpy_kind": "quicklook",
        "quicklook_urls": [
            "https://services.swpc.noaa.gov/images/animations/ovation/south/latest.jpg",
        ],
    },
    {
        "key": "geoelectric_us",
        "title": "NOAA/USGS US Geoelectric Field (1-Min, mV/km)",
        "caption": "Empirical 1-minute North American geoelectric field intensity (mV/km) for power-grid GIC awareness.",
        "category": "terrestrial",
        "sunpy_kind": "quicklook",
        "quicklook_urls": [
            "https://services.swpc.noaa.gov/images/animations/geoelectric/InterMagEarthScope/EmapGraphics_1m/latest.png",
        ],
    },
    {
        "key": "drap_hf",
        "title": "NOAA D-RAP Global HF Radio Absorption",
        "caption": "D-Region Absorption Prediction global map showing HF radio attenuation from solar X-rays and protons.",
        "category": "terrestrial",
        "sunpy_kind": "quicklook",
        "quicklook_urls": [
            "https://services.swpc.noaa.gov/images/d-rap/global.png",
        ],
    },
)


def _check_sunpy_env() -> Dict[str, Any]:
    info: Dict[str, Any] = {
        "sunpy_available": False,
        "sunpy_version": None,
        "astropy_version": None,
        "fido_available": False,
        "error": None,
    }
    try:
        import astropy
        import sunpy

        info["sunpy_version"] = getattr(sunpy, "__version__", None)
        info["astropy_version"] = getattr(astropy, "__version__", None)
    except Exception as exc:
        info["error"] = f"{type(exc).__name__}: {exc}"
        logger.warning("SunPy core import unavailable: %s", info["error"])
        return info

    errors: List[str] = []
    try:
        import sunpy.map  # noqa: F401

        info["sunpy_available"] = True
    except Exception as exc:
        errors.append(f"sunpy.map: {type(exc).__name__}: {exc}")

    try:
        from sunpy.net import Fido  # noqa: F401

        info["fido_available"] = True
    except Exception as exc:
        errors.append(f"sunpy.net.Fido: {type(exc).__name__}: {exc}")

    if errors:
        info["error"] = "; ".join(errors)
        logger.warning("SunPy environment partial/unavailable: %s", info["error"])
    return info


def _image_metrics(path: Path, threshold: int = 12) -> Dict[str, Any]:
    """Compute image pixel dimensions and science-content fill percentage (v5.8)."""
    try:
        import numpy as np
        from PIL import Image
    except ImportError:
        return {}
    if not path.is_file():
        return {}
    try:
        with Image.open(path) as img:
            rgb = np.asarray(img.convert("RGB"))
            signal = np.max(rgb, axis=2) > threshold
            return {
                "width": int(img.width),
                "height": int(img.height),
                "science_fill_percent": round(float(signal.mean() * 100.0), 1),
            }
    except Exception:
        return {}


def _crop_science_content(path: Path, threshold: int = 12, padding_fraction: float = 0.04) -> Path:
    """Trim broad empty black borders while retaining solar/coronal field (v5.8)."""
    try:
        import numpy as np
        from PIL import Image
    except ImportError:
        return path
    if not path.is_file():
        return path
    try:
        with Image.open(path) as src:
            rgb = src.convert("RGB")
            arr = np.asarray(rgb)
            signal = np.max(arr, axis=2) > threshold
            min_row_px = max(4, int(arr.shape[1] * 0.01))
            min_col_px = max(4, int(arr.shape[0] * 0.01))
            ys = np.where(signal.sum(axis=1) >= min_row_px)[0]
            xs = np.where(signal.sum(axis=0) >= min_col_px)[0]
            if not len(xs) or not len(ys):
                return path
            left, right = int(xs[0]), int(xs[-1]) + 1
            top, bottom = int(ys[0]), int(ys[-1]) + 1
            pad_x = int((right - left) * padding_fraction)
            pad_y = int((bottom - top) * padding_fraction)
            box = (
                max(0, left - pad_x),
                max(0, top - pad_y),
                min(rgb.width, right + pad_x),
                min(rgb.height, bottom + pad_y),
            )
            cropped = rgb.crop(box)
            if path.suffix.lower() in (".jpg", ".jpeg"):
                cropped.save(path, "JPEG", quality=95, subsampling=0, optimize=True)
            else:
                cropped.save(path, "PNG", optimize=True)
    except Exception:
        return path
    return path


def _fido_file_count(result: Any) -> int:
    try:
        return int(getattr(result, "file_num", 0) or 0)
    except (TypeError, ValueError):
        return 0


_FIDO_TIME_NAMES = ("t_rec", "end time", "start time", "time", "date", "date-obs", "end_time", "start_time", "date_obs")


def _parse_fido_time(val: Any) -> Optional[datetime]:
    """Parse Fido/VSO/JSOC timestamp values into a timezone-aware UTC datetime."""
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.replace(tzinfo=timezone.utc) if val.tzinfo is None else val.astimezone(timezone.utc)
    cand = getattr(val, "datetime", None)
    if isinstance(cand, datetime):
        return cand.replace(tzinfo=timezone.utc) if cand.tzinfo is None else cand.astimezone(timezone.utc)
    text = str(val).strip()
    if text:
        # Normalize JSOC T_REC strings like "2026.11.29_13:45:00_TAI"
        is_tai = text.endswith("_TAI")
        norm = text
        for suffix in ("_TAI", "_UTC"):
            if norm.endswith(suffix):
                norm = norm[: -len(suffix)]
                break
        if len(norm) >= 19 and norm[4] == "." and norm[7] == "." and norm[10] == "_":
            norm = norm[:4] + "-" + norm[5:7] + "-" + norm[8:10] + "T" + norm[11:]
        if is_tai:
            try:
                from astropy.time import Time

                return Time(norm, scale="tai").utc.to_datetime(timezone=timezone.utc)
            except Exception:
                parsed = parse_utc_timestamp(norm)
                if parsed is not None:
                    return parsed - timedelta(seconds=37)
        parsed = parse_utc_timestamp(norm)
        if parsed is not None:
            return parsed
    try:
        from astropy.time import Time

        dt = Time(val).to_datetime(timezone=timezone.utc)
        return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
    except Exception:
        return None


def _latest_fido_timestamp(result: Any) -> Optional[datetime]:
    """Return the newest parsed UTC timestamp across all Fido result blocks without slicing."""
    best_stamp: Optional[datetime] = None
    for block in result or ():
        try:
            length = len(block)
        except TypeError:
            continue
        if not length:
            continue
        colnames = list(getattr(block, "colnames", []) or [])
        col_map = {str(c).lower(): c for c in colnames}
        cols = [col_map[t] for t in _FIDO_TIME_NAMES if t in col_map]
        for idx in range(length):
            row_dt = None
            for col in cols:
                try:
                    row_dt = _parse_fido_time(block[idx][col])
                except Exception:
                    row_dt = None
                if row_dt is not None:
                    break
            if row_dt is not None and (best_stamp is None or row_dt > best_stamp):
                best_stamp = row_dt
    return best_stamp


def _latest_fido_slice(result: Any) -> Any:
    """Return a one-row Fido block containing the newest timed record across all blocks."""
    best_slice = None
    best_stamp: Optional[datetime] = None
    fallback = None

    for block in result or ():
        try:
            length = len(block)
        except TypeError:
            continue
        if not length:
            continue
        try:
            fallback = block[-1:]
        except Exception:
            pass
        colnames = list(getattr(block, "colnames", []) or [])
        col_map = {str(c).lower(): c for c in colnames}
        cols = [col_map[t] for t in _FIDO_TIME_NAMES if t in col_map]
        for idx in range(length):
            row_dt = None
            for col in cols:
                try:
                    row_dt = _parse_fido_time(block[idx][col])
                except Exception:
                    row_dt = None
                if row_dt is not None:
                    break
            if row_dt is not None and (best_stamp is None or row_dt > best_stamp):
                best_stamp = row_dt
                try:
                    best_slice = block[idx : idx + 1]
                except Exception:
                    pass
    return best_slice if best_slice is not None else fallback


def _extract_jsoc_metadata(result: Any) -> Dict[str, Any]:
    """Extract clean JSON-safe provenance metadata from a JSOC Fido response."""
    if result is None:
        return {}
    block = None
    try:
        block = result["jsoc"]
    except Exception:
        try:
            for item in result:
                block = item
                break
        except Exception:
            block = result
    if block is None:
        return {}
    try:
        if hasattr(block, "show") and len(block) > 0:
            block = block.show()
    except Exception:
        pass
    try:
        if len(block) == 0:
            return {}
        row = block[-1]
    except Exception:
        return {}
    colnames = list(getattr(block, "colnames", []) or [])
    col_map = {str(c).lower(): c for c in colnames}
    keys = (
        "t_rec",
        "telescop",
        "instrume",
        "wavelnth",
        "car_rot",
        "quality",
        "harpnum",
        "noaa_ars",
        "usflux",
        "totusjz",
        "totpot",
        "meangam",
    )
    out: Dict[str, Any] = {}
    for k in keys:
        col = col_map.get(k)
        if not col:
            continue
        try:
            val = row[col]
        except Exception:
            continue
        if val is None or getattr(val, "masked", False):
            continue
        if hasattr(val, "item") and not isinstance(val, (str, bytes)):
            try:
                val = val.item()
            except Exception:
                pass
        if isinstance(val, (int, float, bool)):
            out[k] = val
        else:
            s = str(val).strip()
            if s and s not in ("--", "None", "nan", "NaN"):
                out[k] = s
    return out


def _search_jsoc_single_latest(
    Fido: Any,
    a: Any,
    u: Any,
    Time: Any,
    *,
    series: str,
    segment: str,
    hours: int,
    sample_min: int,
    end: Any,
    jsoc_email: str,
    quality_zero: bool = True,
) -> Any:
    """Query JSOC and re-query a tight 60s window around the latest record so results are never sliced."""
    base_attrs = [
        a.Time(end - hours * u.hour, end),
        a.jsoc.Series(series),
        a.jsoc.Segment(segment),
        a.jsoc.Notify(jsoc_email),
        a.Sample(sample_min * u.minute),
    ]
    res = None
    if quality_zero and hasattr(a.jsoc, "Keyword"):
        try:
            res = Fido.search(*base_attrs, a.jsoc.Keyword("QUALITY") == 0)
            if _fido_file_count(res) == 0:
                res = None
        except Exception:
            res = None
    if res is None:
        res = Fido.search(*base_attrs)
    count = _fido_file_count(res)
    if count == 0:
        return None
    if count == 1:
        return res
    latest_dt = _latest_fido_timestamp(res)
    if latest_dt is None:
        return None
    t_lat = Time(latest_dt)
    narrow = Fido.search(
        a.Time(t_lat - 10 * u.second, t_lat + 10 * u.second),
        a.jsoc.Series(series),
        a.jsoc.Segment(segment),
        a.jsoc.Notify(jsoc_email),
    )
    narrow_count = _fido_file_count(narrow)
    if 1 <= narrow_count <= 2:
        return narrow
    return None


def _search_lasco_vso_latest(
    Fido: Any,
    a: Any,
    u: Any,
    *,
    detector: str,
    end: Any,
) -> Tuple[Any, Optional[str]]:
    """Query VSO for LASCO without unsupported Sample/Physobs filters across progressive windows."""
    inst_attr = getattr(a.Instrument, "lasco", None) or a.Instrument("LASCO")
    det_attr = getattr(a.Detector, detector.lower(), None) or a.Detector(detector)
    for desc, hours in (
        ("VSO 2h", 2),
        ("VSO 24h", 24),
        ("VSO 96h", 96),
    ):
        try:
            res = Fido.search(
                a.Time(end - hours * u.hour, end),
                inst_attr,
                det_attr,
            )
            if _fido_file_count(res):
                selected = _latest_fido_slice(res)
                if selected is not None:
                    return selected, f"SunPy Fido / {desc}"
        except Exception:
            continue
    return None, None


def _parse_jp2_fits_xml_header(raw: bytes) -> Dict[str, Any]:
    """Extract FITS header keywords from an embedded Helioviewer JP2 <fits> XML box."""
    start = raw.find(b"<fits>")
    end = raw.find(b"</fits>", start) if start != -1 else -1
    if start == -1 or end == -1:
        return {}
    xml_bytes = raw[start : end + len(b"</fits>")]
    root = ET.fromstring(xml_bytes)
    header: Dict[str, Any] = {}
    for node in root.iter():
        tag = str(node.tag or "").strip()
        if not tag or tag.lower() in ("fits", "history") or node.text is None:
            continue
        text = node.text.strip()
        if not text:
            continue
        if text.isdigit() or (text.startswith("-") and text[1:].isdigit()):
            header[tag] = int(text)
        else:
            try:
                header[tag] = float(text)
            except ValueError:
                header[tag] = text.replace("\n", " ")
    return header


def _load_sunpy_map(map_path: Path) -> Any:
    """Load a FITS or Helioviewer JP2 file into a SunPy Map, with Pillow+XML fallback for JP2."""
    import sunpy.map

    try:
        smap = sunpy.map.Map(str(map_path))
    except Exception:
        if map_path.suffix.lower() != ".jp2":
            raise
        import numpy as np
        from PIL import Image

        with Image.open(map_path) as img:
            data = np.asarray(img)[::-1]
        header = _parse_jp2_fits_xml_header(map_path.read_bytes())
        if not header:
            raise
        smap = sunpy.map.Map(data, header)
    if isinstance(smap, list):
        smap = smap[0]
    return smap


def _download_helioviewer_jp2(
    source_id: int,
    dest_jp2: Path,
    *,
    query_dt: Optional[datetime] = None,
    timeout_seconds: int = 20,
    api_url: str = _HELIOVIEWER_DEFAULT_JP2_URL,
) -> Tuple[Optional[Path], Optional[str]]:
    """Download the latest Helioviewer JPEG2000 file into ``fits_cache_dir``."""
    import requests

    iso_z = (query_dt or datetime.now(timezone.utc)).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        resp = requests.get(
            api_url,
            params={"date": iso_z, "sourceId": int(source_id)},
            timeout=timeout_seconds,
        )
    except Exception as exc:
        return None, f"{type(exc).__name__}: {exc}"

    if resp.status_code != 200:
        return None, f"HTTP {resp.status_code} from Helioviewer getJP2Image"
    content = resp.content or b""
    if len(content) < 4096:
        return None, "Helioviewer JP2 response too small"
    if not (content.startswith(b"\x00\x00\x00\x0cjP  \r\n\x87\n") or b"ftypjp2" in content[:32]):
        return None, "Helioviewer response is not a valid JP2 file"

    dest_jp2.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dest_jp2.with_suffix(".jp2.tmp")
    tmp_path.write_bytes(content)
    tmp_path.replace(dest_jp2)
    return dest_jp2, None


def _try_helioviewer_jp2_plate(
    entry: Dict[str, Any],
    dest_png: Path,
    fits_cache_dir: Path,
    *,
    timeout_seconds: int = 20,
) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """Fetch a Helioviewer JP2 quicklook map and render it via SunPy Map."""
    source_id = (
        _HELIOVIEWER_SOURCE_IDS.get(str(entry.get("key") or ""))
        or _HELIOVIEWER_SOURCE_IDS.get(str(entry.get("sunpy_kind") or ""))
    )
    if source_id is None:
        return None, None, "No Helioviewer sourceId configured"
    api_urls = (
        _HELIOVIEWER_JP2_URLS.get(str(entry.get("key") or ""))
        or _HELIOVIEWER_JP2_URLS.get(str(entry.get("sunpy_kind") or ""))
        or (_HELIOVIEWER_DEFAULT_JP2_URL,)
    )
    jp2_target = fits_cache_dir / f"{entry['key']}_helioviewer.jp2"
    errs: List[str] = []
    for api_url in api_urls:
        jp2_path, dl_err = _download_helioviewer_jp2(
            source_id,
            jp2_target,
            timeout_seconds=timeout_seconds,
            api_url=api_url,
        )
        if jp2_path is None:
            errs.append(dl_err or "Helioviewer JP2 download failed")
            continue
        is_rob = "swhv.oma.be" in api_url
        badge = "SunPy Map / ROB SWHV JP2" if is_rob else "SunPy Map / Helioviewer JP2"
        src_label = (
            "SunPy Map / ROB SWHV JP2 (Quicklook)"
            if is_rob
            else "SunPy Map / Helioviewer JP2 (Quicklook)"
        )
        try:
            obs_iso = _render_fits_with_sunpy(
                jp2_path,
                dest_png,
                entry["title"],
                entry["sunpy_kind"],
                badge_label=badge,
                is_jp2=True,
            )
            return obs_iso, src_label, None
        except Exception as exc:
            errs.append(f"{type(exc).__name__}: {exc}")
    return None, None, "; ".join(errs) if errs else "Helioviewer JP2 download failed"


@contextlib.contextmanager
def _quiet_sunpy_map_metadata() -> Iterator[None]:
    """Suppress benign SunpyMetadataWarning and observer/solar-radius info logs during Map rendering."""
    sunpy_logger = logging.getLogger("sunpy")
    mapbase_logger = logging.getLogger("sunpy.map.mapbase")
    prev_sunpy_lvl = sunpy_logger.level
    prev_mapbase_lvl = mapbase_logger.level
    sunpy_logger.setLevel(logging.ERROR)
    mapbase_logger.setLevel(logging.ERROR)
    try:
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", message=".*Missing metadata for.*")
            try:
                from sunpy.util.exceptions import SunpyMetadataWarning  # type: ignore[import-not-found]

                warnings.filterwarnings("ignore", category=SunpyMetadataWarning)
            except Exception:
                pass
            yield
    finally:
        sunpy_logger.setLevel(prev_sunpy_lvl)
        mapbase_logger.setLevel(prev_mapbase_lvl)


def _crop_solo_eui_map(smap: Any, *, fov_rsun: float = 1.55) -> Any:
    """Crop wide-field Solar Orbiter EUI FSI maps to ``±fov_rsun`` around disk center."""
    from astropy.coordinates import SkyCoord
    import astropy.units as u

    rsun_arcsec: Optional[float] = None
    try:
        rsun_obs = getattr(smap, "rsun_obs", None)
        if rsun_obs is not None:
            rsun_arcsec = float(rsun_obs.to_value(u.arcsec))
    except Exception:
        rsun_arcsec = None
    if rsun_arcsec is None:
        meta = getattr(smap, "meta", {}) or {}
        for k in ("rsun_arc", "RSUN_ARC"):
            if meta.get(k) is not None:
                try:
                    rsun_arcsec = float(meta[k])
                    break
                except (TypeError, ValueError):
                    pass
    if rsun_arcsec is None or not (100.0 <= rsun_arcsec <= 10000.0):
        return smap
    half = float(fov_rsun) * rsun_arcsec * u.arcsec
    bl = SkyCoord(-half, -half, frame=smap.coordinate_frame)
    tr = SkyCoord(half, half, frame=smap.coordinate_frame)
    sub = smap.submap(bl, top_right=tr)
    data = getattr(sub, "data", None)
    if data is not None and min(data.shape) >= 64:
        return sub
    return smap


def _render_fits_with_sunpy(
    fits_path: Path,
    dest_png: Path,
    title: str,
    sunpy_kind: str,
    *,
    badge_label: str = "SunPy FITS",
    is_jp2: bool = False,
) -> Optional[str]:
    """Render a SunPy Map FITS/JP2 file to a clean high-contrast PNG and return ISO obs time."""
    import matplotlib
    matplotlib.use("Agg", force=True)
    import matplotlib.pyplot as plt
    import astropy.units as u

    with _quiet_sunpy_map_metadata():
        smap = _load_sunpy_map(fits_path)

    observed = smap.date.to_datetime(timezone.utc)
    if observed.tzinfo is None:
        observed = observed.replace(tzinfo=timezone.utc)
    obs_iso = observed.isoformat()

    if sunpy_kind == "solo_eui":
        try:
            with _quiet_sunpy_map_metadata():
                smap = _crop_solo_eui_map(smap, fov_rsun=1.55)
        except Exception:
            pass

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
        with _quiet_sunpy_map_metadata():
            ax = fig.add_subplot(projection=smap)
            plot_kwargs: Dict[str, Any] = {}
            if cmap is not None:
                plot_kwargs["cmap"] = cmap
            try:
                if sunpy_kind == "hmi_mag" or is_jp2:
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
            f"{title} [{badge_label}]",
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
    import warnings
    from astropy.time import Time
    import astropy.units as u
    from sunpy.net import Fido, attrs as a

    kind = entry["sunpy_kind"]
    end = Time.now()
    selected = None
    source_label = "SunPy Fido / VSO FITS"

    if kind == "aia":
        wl = int(entry["wavelength"]) * u.angstrom
        for desc, attrs in (
            ("VSO 3h sampled", (a.Time(end - 3 * u.hour, end), a.Instrument("AIA"), a.Wavelength(wl), a.Sample(45 * u.minute))),
            ("VSO 12h sampled", (a.Time(end - 12 * u.hour, end), a.Instrument("AIA"), a.Wavelength(wl), a.Sample(60 * u.minute))),
        ):
            try:
                res = Fido.search(*attrs)
                if _fido_file_count(res):
                    selected = _latest_fido_slice(res)
                    if selected is not None:
                        source_label = f"SunPy Fido / {desc}"
                        break
            except Exception:
                continue
    elif kind in ("hmi_mag", "hmi_cont"):
        physobs = a.Physobs.los_magnetic_field if kind == "hmi_mag" else a.Physobs.intensity
        segment = "magnetogram" if kind == "hmi_mag" else "continuum"
        # Try direct-HTTP VSO first (no DRMS queue wait or JSOC export email)
        for desc, attrs in (
            ("VSO 24h sampled", (a.Time(end - 24 * u.hour, end), a.Instrument.hmi, physobs, a.Sample(45 * u.minute))),
            ("VSO 72h sampled", (a.Time(end - 72 * u.hour, end), a.Instrument.hmi, physobs, a.Sample(120 * u.minute))),
        ):
            try:
                res = Fido.search(*attrs)
                if _fido_file_count(res):
                    selected = _latest_fido_slice(res)
                    if selected is not None:
                        source_label = f"SunPy Fido / {desc}"
                        break
            except Exception:
                continue
        if selected is None and jsoc_email:
            nrt_series = "hmi.M_45s_nrt" if kind == "hmi_mag" else "hmi.Ic_45s_nrt"
            try:
                selected = _search_jsoc_single_latest(
                    Fido,
                    a,
                    u,
                    Time,
                    series=nrt_series,
                    segment=segment,
                    hours=6,
                    sample_min=45,
                    end=end,
                    jsoc_email=jsoc_email,
                )
                if selected is not None:
                    jsoc_meta = _extract_jsoc_metadata(selected)
                    cr_str = f", CR {jsoc_meta['car_rot']}" if jsoc_meta.get("car_rot") is not None else ""
                    source_label = f"SunPy Fido / JSOC ({nrt_series}{cr_str})"
            except Exception:
                selected = None
        if selected is None and jsoc_email:
            series = "hmi.M_45s" if kind == "hmi_mag" else "hmi.Ic_45s"
            try:
                selected = _search_jsoc_single_latest(
                    Fido,
                    a,
                    u,
                    Time,
                    series=series,
                    segment=segment,
                    hours=120,
                    sample_min=180,
                    end=end,
                    jsoc_email=jsoc_email,
                )
                if selected is not None:
                    jsoc_meta = _extract_jsoc_metadata(selected)
                    cr_str = f", CR {jsoc_meta['car_rot']}" if jsoc_meta.get("car_rot") is not None else ""
                    source_label = f"SunPy Fido / JSOC ({series}{cr_str})"
            except Exception:
                selected = None
    elif kind == "solo_eui":
        wl_nm = float(entry.get("wavelength_nm") or 17.4)
        soar_prod = str(entry.get("soar_product") or "eui-fsi174-image").lower()
        if not hasattr(a, "soar"):
            try:
                import sunpy_soar  # noqa: F401  # type: ignore[import-not-found]
            except Exception:
                pass
        if hasattr(a, "soar"):
            for days, lvl in ((30, 2), (30, 1)):
                try:
                    res_s = Fido.search(
                        a.Time(end - days * u.day, end),
                        a.Instrument("EUI"),
                        a.soar.Product(soar_prod),
                        a.Level(lvl),
                    )
                    if _fido_file_count(res_s):
                        selected = _latest_fido_slice(res_s)
                        if selected is not None:
                            source_label = f"SunPy Fido / SOAR (L{lvl}, {days}d)"
                            break
                except Exception:
                    continue
        if selected is None:
            try:
                res = Fido.search(
                    a.Time(end - 30 * u.day, end),
                    a.Instrument("EUI"),
                    a.Wavelength(wl_nm * u.nm),
                    a.Level(2),
                )
                if _fido_file_count(res):
                    selected = _latest_fido_slice(res)
                    if selected is not None:
                        source_label = "SunPy Fido / VSO (L2, 30d)"
            except Exception:
                selected = None
        if selected is not None:
            latest_dt = _latest_fido_timestamp(selected)
            if latest_dt is not None:
                now_dt = datetime.now(timezone.utc)
                if (now_dt - latest_dt).total_seconds() / 3600.0 > DEFAULT_SUNPY_MAX_AGE_HOURS:
                    hv_obs, hv_src, _hv_err = _try_helioviewer_jp2_plate(entry, dest_png, fits_cache_dir)
                    if hv_obs is not None and hv_src is not None:
                        return hv_obs, hv_src, None
    elif kind in ("lasco_c2", "lasco_c3"):
        det = "C2" if kind == "lasco_c2" else "C3"
        selected, lasco_src = _search_lasco_vso_latest(Fido, a, u, detector=det, end=end)
        if lasco_src:
            source_label = lasco_src

    vso_err: Optional[str] = None
    if selected is None:
        vso_err = "No matching VSO/JSOC FITS records in search window"
    else:
        latest_dt = _latest_fido_timestamp(selected)
        if latest_dt is not None:
            age_h = (datetime.now(timezone.utc) - latest_dt).total_seconds() / 3600.0
            if age_h > DEFAULT_SUNPY_MAX_AGE_HOURS:
                vso_err = f"VSO/JSOC FITS stale ({age_h:.1f}h old > {DEFAULT_SUNPY_MAX_AGE_HOURS:.0f}h limit)"
        if vso_err is None:
            try:
                fits_cache_dir.mkdir(parents=True, exist_ok=True)
                dl = _build_fast_parfive_downloader()
                fetch_kw: Dict[str, Any] = {"path": str(fits_cache_dir / "{file}"), "progress": False}
                if dl is not None:
                    fetch_kw["downloader"] = dl
                with warnings.catch_warnings():
                    warnings.filterwarnings("ignore", message=".*not the main thread.*", module="parfive.*")
                    fetched = Fido.fetch(selected, **fetch_kw)
                if not fetched:
                    vso_err = "Fido.fetch returned no local FITS file"
                else:
                    fits_path = Path(str(fetched[0]))
                    if not fits_path.is_file():
                        vso_err = f"Fetched FITS missing on disk: {fits_path.name}"
                    else:
                        obs_iso = _render_fits_with_sunpy(fits_path, dest_png, entry["title"], kind)
                        return obs_iso, source_label, None
            except Exception as exc:
                if kind not in ("lasco_c2", "lasco_c3", "solo_eui"):
                    raise
                vso_err = f"{type(exc).__name__}: {exc}"

    if kind in ("lasco_c2", "lasco_c3", "solo_eui"):
        hv_obs, hv_src, hv_err = _try_helioviewer_jp2_plate(entry, dest_png, fits_cache_dir)
        if hv_obs is not None and hv_src is not None:
            return hv_obs, hv_src, None
        return None, None, f"VSO/SOAR FITS unavailable ({vso_err}); Helioviewer JP2 failed ({hv_err})"

    return None, None, vso_err or "No matching VSO/JSOC FITS records in search window"


def acquire_solar_imagery(
    output_dir: str | Path,
    fits_cache_dir: str | Path,
    *,
    network_enabled: bool = True,
    enable_sunpy: bool = True,
    enable_stereo: bool = True,
    jsoc_email: str = "",
    timeout_seconds: int = 20,
    fido_timeout_seconds: int = 65,
    max_sunpy_age_hours: float = DEFAULT_SUNPY_MAX_AGE_HOURS,
    reference_time: Optional[datetime] = None,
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
        "helioviewer_jp2_count": 0,
        "sdo_fallback_count": 0,
        "quicklook_count": 0,
        "failed_count": 0,
        "hmi_magnetogram_fits_path": None,
        "items": [],
        "unavailable": [],
    }
    if not network_enabled:
        return [], status

    out_dir = Path(output_dir)
    if out_dir.exists():
        shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True, exist_ok=True)
    fits_dir = Path(fits_cache_dir)

    now_ref = (reference_time or datetime.now(timezone.utc)).astimezone(timezone.utc)
    acquired: List[Dict[str, Any]] = []
    use_fido = bool(enable_sunpy and env_info["sunpy_available"] and env_info["fido_available"])
    stereo_sep = estimate_stereo_a_separation_deg()
    aia_vso_broken = False
    last_aia_err = ""

    for entry in _IMAGERY_CATALOG:
        key = entry["key"]
        if entry["category"] == "stereo" and not enable_stereo:
            continue
        title = (
            f"{entry['title']} ({stereo_sep:+.1f} deg HEE)"
            if entry["category"] == "stereo"
            else entry["title"]
        )

        plate_ok = False
        obs_time: Optional[str] = None
        source_label = ""
        method = ""
        dest_file: Optional[Path] = None
        err_msg: Optional[str] = None
        sunpy_err: Optional[str] = None
        fallback_reason: Optional[str] = None
        src_dims: Optional[str] = None
        fin_dims: Optional[str] = None
        fill_pct: Optional[float] = None
        stale_candidate: Optional[Dict[str, Any]] = None
        stale_backup = out_dir / f".{key}.stale.png"
        png_target = out_dir / f"{key}.png"

        # 1. Try authentic SunPy Fido VSO/JSOC FITS rendering when applicable
        if use_fido and entry["sunpy_kind"] != "quicklook":
            if entry["sunpy_kind"] == "aia" and aia_vso_broken:
                err_msg = f"VSO AIA circuit-breaker active after prior failure ({last_aia_err})"
            else:
                eff_timeout = (
                    max(int(fido_timeout_seconds), 120)
                    if (entry["sunpy_kind"] in ("hmi_mag", "hmi_cont") and jsoc_email.strip())
                    else (
                        min(max(int(fido_timeout_seconds), 45), 55)
                        if entry["sunpy_kind"] == "solo_eui"
                        else min(int(fido_timeout_seconds), 35)
                    )
                )
                try:
                    fido_obs, fido_src, fido_err = run_with_hard_timeout(
                        _try_sunpy_fido_plate,
                        eff_timeout,
                        {**entry, "title": title},
                        png_target,
                        fits_dir,
                        jsoc_email=jsoc_email.strip(),
                    )
                    if png_target.is_file() and fido_src:
                        if png_target.stat().st_size < 2048:
                            png_target.unlink(missing_ok=True)
                            err_msg = "SunPy FITS render produced undersized/corrupt image"
                        else:
                            pre = _image_metrics(png_target)
                            pre_fill = pre.get("science_fill_percent")
                            if pre_fill is not None and float(pre_fill) < 0.5:
                                png_target.unlink(missing_ok=True)
                                err_msg = "SunPy FITS render produced blank image"
                            else:
                                _crop_science_content(png_target)
                                post = _image_metrics(png_target)
                                cand_src_dims = f"{pre['width']} x {pre['height']}" if pre.get("width") else None
                                cand_fin_dims = f"{post['width']} x {post['height']}" if post.get("width") else cand_src_dims
                                cand_fill = post.get("science_fill_percent", pre_fill)
                                is_hv_jp2 = ("Helioviewer JP2" in fido_src) or ("SWHV JP2" in fido_src)
                                fido_age_h = _obs_age_hours(fido_obs, now_ref)
                                has_hv = (key in _HELIOVIEWER_SOURCE_IDS or entry["sunpy_kind"] in _HELIOVIEWER_SOURCE_IDS) and not is_hv_jp2
                                has_ql = bool(entry.get("quicklook_urls"))
                                if fido_age_h is not None and fido_age_h > float(max_sunpy_age_hours) and (has_hv or has_ql):
                                    png_target.replace(stale_backup)
                                    stale_candidate = {
                                        "obs_time": fido_obs,
                                        "source_label": fido_src,
                                        "is_hv_jp2": is_hv_jp2,
                                        "age_h": fido_age_h,
                                        "src_dims": cand_src_dims,
                                        "fin_dims": cand_fin_dims,
                                        "fill_pct": cand_fill,
                                    }
                                    err_msg = f"SunPy image stale ({fido_age_h:.1f}h old > {float(max_sunpy_age_hours):.0f}h limit)"
                                    logger.info("SunPy image for %s is stale (%.1fh old); trying fallback sources", key, fido_age_h)
                                else:
                                    plate_ok = True
                                    obs_time = fido_obs
                                    source_label = fido_src
                                    method = "sunpy_helioviewer_jp2" if is_hv_jp2 else "sunpy_fido_fits"
                                    dest_file = png_target
                                    src_dims = cand_src_dims
                                    fin_dims = cand_fin_dims
                                    fill_pct = cand_fill
                                    if is_hv_jp2:
                                        status["helioviewer_jp2_count"] += 1
                                    else:
                                        status["fits_rendered_count"] += 1
                                        if key == "sdo_hmi_magnetogram":
                                            from solar_mission_control.providers.sunpy.hmi_reproject import (
                                                find_latest_hmi_magnetogram_fits,
                                            )

                                            hmi_fits = find_latest_hmi_magnetogram_fits(fits_dir)
                                            if hmi_fits is not None:
                                                status["hmi_magnetogram_fits_path"] = str(hmi_fits)
                    else:
                        err_msg = fido_err or "Fido returned no output"
                except concurrent.futures.TimeoutError:
                    err_msg = f"SunPy Fido timed out after {eff_timeout}s"
                except Exception as exc:
                    err_msg = f"{type(exc).__name__}: {exc}"
                if not plate_ok and stale_candidate is None and entry["sunpy_kind"] == "aia" and err_msg:
                    low_err = err_msg.lower()
                    if any(tok in low_err for tok in ("timed out", "timeout", "connect", "fido.fetch")):
                        aia_vso_broken = True
                        last_aia_err = err_msg
            if (
                not plate_ok
                and (stale_candidate is None or not stale_candidate["is_hv_jp2"])
                and (key in _HELIOVIEWER_SOURCE_IDS or entry["sunpy_kind"] in _HELIOVIEWER_SOURCE_IDS)
            ):
                try:
                    hv_obs, hv_src, hv_err = run_with_hard_timeout(
                        _try_helioviewer_jp2_plate,
                        min(25, int(timeout_seconds) + 5),
                        {**entry, "title": title},
                        png_target,
                        fits_dir,
                    )
                    if png_target.is_file() and hv_src and png_target.stat().st_size >= 2048:
                        pre = _image_metrics(png_target)
                        pre_fill = pre.get("science_fill_percent")
                        if pre_fill is not None and float(pre_fill) < 0.5:
                            png_target.unlink(missing_ok=True)
                        else:
                            _crop_science_content(png_target)
                            post = _image_metrics(png_target)
                            cand_src_dims = f"{pre['width']} x {pre['height']}" if pre.get("width") else None
                            cand_fin_dims = f"{post['width']} x {post['height']}" if post.get("width") else cand_src_dims
                            cand_fill = post.get("science_fill_percent", pre_fill)
                            hv_age_h = _obs_age_hours(hv_obs, now_ref)
                            if hv_age_h is not None and hv_age_h > float(max_sunpy_age_hours) and entry.get("quicklook_urls"):
                                if stale_candidate is None or (stale_candidate["age_h"] is not None and hv_age_h < stale_candidate["age_h"]):
                                    png_target.replace(stale_backup)
                                    stale_candidate = {
                                        "obs_time": hv_obs,
                                        "source_label": hv_src,
                                        "is_hv_jp2": True,
                                        "age_h": hv_age_h,
                                        "src_dims": cand_src_dims,
                                        "fin_dims": cand_fin_dims,
                                        "fill_pct": cand_fill,
                                    }
                                else:
                                    png_target.unlink(missing_ok=True)
                                err_msg = f"Helioviewer JP2 image stale ({hv_age_h:.1f}h old > {float(max_sunpy_age_hours):.0f}h limit)"
                            else:
                                plate_ok = True
                                obs_time = hv_obs
                                source_label = hv_src
                                method = "sunpy_helioviewer_jp2"
                                dest_file = png_target
                                src_dims = cand_src_dims
                                fin_dims = cand_fin_dims
                                fill_pct = cand_fill
                                status["helioviewer_jp2_count"] += 1
                                if stale_candidate is not None and err_msg:
                                    fallback_reason = err_msg
                                err_msg = None
                    elif hv_err:
                        err_msg = f"{err_msg}; Helioviewer JP2: {hv_err}" if err_msg else hv_err
                except Exception as hv_exc:
                    hv_msg = f"{type(hv_exc).__name__}: {hv_exc}"
                    err_msg = f"{err_msg}; Helioviewer JP2: {hv_msg}" if err_msg else hv_msg
            if not plate_ok:
                sunpy_err = err_msg or env_info.get("error") or "SunPy FITS unavailable"
                logger.info("SunPy FITS unavailable for %s (%s); trying direct/quicklook fallback", key, sunpy_err)
        elif entry["sunpy_kind"] != "quicklook":
            sunpy_err = env_info.get("error") or ("SunPy disabled" if not enable_sunpy else "SunPy environment unavailable")

        # 2. Fall back to NASA SDO Direct / official observatory quicklook imagery
        if not plate_ok:
            for url in entry.get("quicklook_urls", []):
                ext = ".png" if (url.lower().split("?")[0].endswith(".png") or "takescreenshot" in url.lower()) else ".jpg"
                img_target = out_dir / f"{key}{ext}"
                dl = download_image(
                    key,
                    url,
                    img_target,
                    timeout_seconds=timeout_seconds,
                    network_enabled=True,
                )
                if dl.ok and dl.path is not None and dl.path.is_file():
                    dl_age_h = _obs_age_hours(dl.observation_time_utc, now_ref)
                    if (
                        stale_candidate is not None
                        and dl_age_h is not None
                        and stale_candidate["age_h"] is not None
                        and dl_age_h > stale_candidate["age_h"]
                    ):
                        dl.path.unlink(missing_ok=True)
                        err_msg = f"Fallback image older than existing SunPy render ({dl_age_h:.1f}h > {stale_candidate['age_h']:.1f}h)"
                        continue
                    plate_ok = True
                    obs_time = dl.observation_time_utc or now_ref.isoformat()
                    if entry["category"] == "sdo":
                        if sunpy_err or not env_info["sunpy_available"]:
                            source_label = "NASA SDO Direct (SunPy Fallback)"
                        else:
                            source_label = "NASA SDO Direct"
                        method = "sdo_direct_fallback" if (use_fido or enable_sunpy) else "sdo_direct"
                        status["sdo_fallback_count"] += 1
                    elif entry["category"] == "lasco":
                        source_label = "NOAA GOES-19 CCOR-1 Official Quicklook" if key == "goes_ccor1" else "SOHO/LASCO Official Quicklook"
                        method = "quicklook_fallback" if entry["sunpy_kind"] != "quicklook" else "quicklook"
                    elif entry["category"] == "solo":
                        source_label = "ESA / ROB SWHV Quicklook (SunPy Fallback)"
                        method = "quicklook_fallback"
                    elif entry["category"] == "stereo":
                        source_label = "STEREO-A Beacon Quicklook"
                        method = "quicklook"
                    elif entry["category"] == "suvi":
                        source_label = "NOAA GOES-R SUVI Official Quicklook"
                        method = "quicklook"
                    elif entry["category"] == "terrestrial":
                        source_label = "NOAA SWPC / USGS Official Quicklook"
                        method = "quicklook"
                    elif entry["category"] in ("aurora", "synoptic"):
                        source_label = "NOAA SWPC Official Quicklook"
                        method = "quicklook"
                    else:
                        source_label = "Official Observatory Quicklook"
                        method = "quicklook_fallback" if entry["sunpy_kind"] != "quicklook" else "quicklook"
                    dest_file = dl.path
                    pre = _image_metrics(dl.path)
                    if key.startswith(("sdo_", "lasco_", "stereo_")):
                        _crop_science_content(dl.path)
                    post = _image_metrics(dl.path)
                    src_dims = f"{pre['width']} x {pre['height']}" if pre.get("width") else None
                    fin_dims = f"{post['width']} x {post['height']}" if post.get("width") else src_dims
                    fill_pct = post.get("science_fill_percent", pre.get("science_fill_percent"))
                    status["quicklook_count"] += 1
                    err_msg = None
                    break
                err_msg = dl.error or err_msg

        if not plate_ok and stale_candidate is not None and stale_backup.is_file():
            stale_backup.replace(png_target)
            plate_ok = True
            obs_time = stale_candidate["obs_time"]
            source_label = stale_candidate["source_label"]
            method = "sunpy_helioviewer_jp2" if stale_candidate["is_hv_jp2"] else "sunpy_fido_fits"
            dest_file = png_target
            src_dims = stale_candidate["src_dims"]
            fin_dims = stale_candidate["fin_dims"]
            fill_pct = stale_candidate["fill_pct"]
            if stale_candidate["is_hv_jp2"]:
                status["helioviewer_jp2_count"] += 1
            else:
                status["fits_rendered_count"] += 1
            fallback_reason = f"{err_msg}; fallback sources unavailable" if err_msg else "Fallback sources unavailable"
        stale_backup.unlink(missing_ok=True)

        if fallback_reason is None and method in ("sdo_direct_fallback", "quicklook_fallback"):
            fallback_reason = sunpy_err
        if plate_ok and dest_file is not None:
            acquired.append({
                "key": key,
                "title": title,
                "caption": entry["caption"],
                "category": entry["category"],
                "source": source_label,
                "method": method,
                "observation_time_utc": obs_time,
                "filename": dest_file.name,
                "staged_path": str(dest_file),
                "source_dimensions": src_dims,
                "final_dimensions": fin_dims,
                "science_fill_percent": fill_pct,
                "fallback_reason": fallback_reason,
            })
        else:
            status["failed_count"] += 1
            status["unavailable"].append({
                "key": key,
                "title": title,
                "reason": err_msg or sunpy_err or "Observatory image unavailable",
            })

        status["items"].append({
            "key": key,
            "title": title,
            "category": entry["category"],
            "method": method or "unavailable",
            "source": source_label or "Unavailable",
            "observation_time_utc": obs_time,
            "ok": plate_ok,
            "fallback_reason": fallback_reason,
            "error": None if plate_ok else (err_msg or sunpy_err),
        })

    return acquired, status
