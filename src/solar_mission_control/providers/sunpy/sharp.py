"""JSOC Spaceweather HMI Active Region Patch (SHARP) context plate & parameter loader."""

from __future__ import annotations

import math
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from solar_mission_control.providers.sunpy.imagery import _build_fast_parfive_downloader, _fido_file_count, _parse_fido_time


def _opt_float(val: Any) -> Optional[float]:
    if val is None or isinstance(val, bool):
        return None
    try:
        out = float(val)
    except (TypeError, ValueError):
        return None
    return out if math.isfinite(out) else None


def compute_pil_mask_diagnostics(
    magnetogram_2d: Any,
    *,
    threshold_g: float = 150.0,
    dilation_px: int = 2,
    pixel_scale_mm: float = 0.36,
) -> Dict[str, Any]:
    """Compute pure-NumPy Polarity Inversion Line (PIL) mask, unsigned flux, and gradient metrics."""
    arr = np.asarray(magnetogram_2d, dtype=float)
    if arr.ndim != 2 or arr.shape[0] < 3 or arr.shape[1] < 3:
        return {"available": False, "pil_pixel_count": 0, "threshold_g": float(threshold_g)}

    valid = np.isfinite(arr)
    if not np.any(valid):
        return {"available": False, "pil_pixel_count": 0, "threshold_g": float(threshold_g)}

    clean = np.where(valid, arr, 0.0)
    pos = clean >= float(threshold_g)
    neg = clean <= -float(threshold_g)

    rad = max(1, int(dilation_px))
    def _dilate(mask: np.ndarray) -> np.ndarray:
        padded = np.pad(mask, rad, mode="constant", constant_values=False)
        h, w = mask.shape
        out = np.zeros_like(mask, dtype=bool)
        for dy in range(-rad, rad + 1):
            for dx in range(-rad, rad + 1):
                y0 = rad + dy
                x0 = rad + dx
                out |= padded[y0 : y0 + h, x0 : x0 + w]
        return out

    pil_mask = _dilate(pos) & _dilate(neg) & valid
    pil_count = int(np.count_nonzero(pil_mask))
    if pil_count == 0:
        return {
            "available": True,
            "pil_pixel_count": 0,
            "pil_length_mm": 0.0,
            "pil_unsigned_flux_mx": 0.0,
            "pil_max_grad_g_per_mm": None,
            "pil_mean_grad_g_per_mm": None,
            "threshold_g": float(threshold_g),
        }

    gy, gx = np.gradient(clean)
    grad_mag = np.hypot(gy, gx) / max(1e-6, float(pixel_scale_mm))
    pil_grad = grad_mag[pil_mask]
    px_area_cm2 = (float(pixel_scale_mm) * 1.0e8) ** 2
    pil_flux_mx = float(np.sum(np.abs(clean[pil_mask])) * px_area_cm2)
    return {
        "available": True,
        "pil_pixel_count": pil_count,
        "pil_length_mm": round(pil_count * float(pixel_scale_mm), 2),
        "pil_unsigned_flux_mx": pil_flux_mx,
        "pil_max_grad_g_per_mm": round(float(np.max(pil_grad)), 2),
        "pil_mean_grad_g_per_mm": round(float(np.mean(pil_grad)), 2),
        "threshold_g": float(threshold_g),
    }


def _row_to_dict(row: Any, colnames: Sequence[str]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for col in colnames:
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
        out[str(col).lower()] = val
    return out


def _select_best_sharp_record(
    result: Any,
    active_regions: Sequence[Dict[str, Any]] = (),
) -> Optional[Dict[str, Any]]:
    """Select the highest-priority SHARP record (matching top flare AR if present) without slicing."""
    if result is None:
        return None
    block = None
    try:
        block = result["jsoc"]
    except Exception:
        try:
            if len(result) > 0:
                block = result[0]
        except Exception:
            block = result
    if block is None:
        return None
    try:
        if hasattr(block, "show") and len(block) > 0:
            block = block.show()
    except Exception:
        pass
    try:
        n_rows = len(block)
    except Exception:
        return None
    if n_rows == 0:
        return None

    colnames = list(getattr(block, "colnames", []) or [])
    ar_priority: Dict[str, int] = {}
    sorted_ars = sorted(
        [r for r in active_regions if isinstance(r, dict)],
        key=lambda r: (
            float(r.get("x_flare_probability") or r.get("x_flare_prob") or 0.0),
            float(r.get("m_flare_probability") or r.get("m_flare_prob") or 0.0),
            float(r.get("area") or 0.0),
        ),
        reverse=True,
    )
    for rank, ar in enumerate(sorted_ars):
        reg = str(ar.get("region") or "").strip()
        if reg:
            ar_priority[reg] = len(sorted_ars) - rank

    candidates: List[Tuple[int, datetime, float, Dict[str, Any]]] = []
    for idx in range(n_rows):
        row_d = _row_to_dict(block[idx], colnames)
        t_rec_raw = row_d.get("t_rec")
        harp_raw = row_d.get("harpnum")
        t_dt = _parse_fido_time(t_rec_raw)
        if t_dt is None or harp_raw is None:
            continue
        try:
            harpnum = int(harp_raw)
        except (TypeError, ValueError):
            continue
        noaa_ars = str(row_d.get("noaa_ars") or "").strip()
        prio = 0
        for tok in noaa_ars.replace(";", ",").split(","):
            tok_c = tok.strip()
            if tok_c in ar_priority:
                prio = max(prio, ar_priority[tok_c])
        try:
            usflux = float(row_d.get("usflux") or 0.0)
        except (TypeError, ValueError):
            usflux = 0.0
        candidates.append((prio, t_dt, usflux, {
            "harpnum": harpnum,
            "t_rec": str(t_rec_raw),
            "t_rec_dt": t_dt,
            "noaa_ars": noaa_ars or None,
            "car_rot": row_d.get("car_rot"),
            "usflux": _opt_float(row_d.get("usflux")),
            "totusjz": _opt_float(row_d.get("totusjz")),
            "totpot": _opt_float(row_d.get("totpot")),
            "meangam": _opt_float(row_d.get("meangam")),
            "meanjzh": _opt_float(row_d.get("meanjzh")),
            "meanalp": _opt_float(row_d.get("meanalp")),
            "meanshr": _opt_float(row_d.get("meanshr")),
            "r_value": _opt_float(row_d.get("r_value")),
            "absnjzh": _opt_float(row_d.get("absnjzh")),
        }))

    if not candidates:
        return None
    candidates.sort(key=lambda c: (c[0], c[1], c[2]), reverse=True)
    best = dict(candidates[0][3])
    same_harp = sorted(
        [c[3] for c in candidates if c[3]["harpnum"] == best["harpnum"]],
        key=lambda r: r["t_rec_dt"],
    )
    if len(same_harp) >= 2:
        earliest, latest = same_harp[0], same_harp[-1]
        dt_hours = (latest["t_rec_dt"] - earliest["t_rec_dt"]).total_seconds() / 3600.0
        if dt_hours >= 0.25:
            best["evolution_window_hours"] = round(dt_hours, 2)
            if latest.get("meanshr") is not None and earliest.get("meanshr") is not None:
                best["d_meanshr_deg_per_hr"] = round((latest["meanshr"] - earliest["meanshr"]) / dt_hours, 3)
            if latest.get("meangam") is not None and earliest.get("meangam") is not None:
                best["d_meangam_deg_per_hr"] = round((latest["meangam"] - earliest["meangam"]) / dt_hours, 3)
            if latest.get("usflux") is not None and earliest.get("usflux") is not None and abs(earliest["usflux"]) > 0.0:
                best["d_usflux_pct_per_hr"] = round(
                    100.0 * (latest["usflux"] - earliest["usflux"]) / (abs(earliest["usflux"]) * dt_hours),
                    3,
                )
    return best


def _render_sharp_fits(fits_path: Path, dest_png: Path, meta: Dict[str, Any]) -> str:
    import matplotlib
    matplotlib.use("Agg", force=True)
    import matplotlib.pyplot as plt
    import sunpy.map

    smap = sunpy.map.Map(str(fits_path))
    if isinstance(smap, list):
        smap = smap[0]
    try:
        meta["pil_diagnostics"] = compute_pil_mask_diagnostics(smap.data)
    except Exception:
        meta["pil_diagnostics"] = {"available": False}
    obs = smap.date.to_datetime(timezone.utc)
    if obs.tzinfo is None:
        obs = obs.replace(tzinfo=timezone.utc)

    dest_png.parent.mkdir(parents=True, exist_ok=True)
    fig = plt.figure(figsize=(8.0, 6.0), dpi=135, facecolor="#050b14")
    try:
        ax = fig.add_subplot(projection=smap)
        try:
            smap.plot(axes=ax, cmap="hmimag")
        except Exception:
            smap.plot(axes=ax, cmap="RdBu_r")
        ax.set_title("")
        try:
            for c in ax.coords:
                c.set_axislabel("")
                c.set_ticks_visible(False)
                c.set_ticklabel_visible(False)
        except Exception:
            ax.set_axis_off()
        ar_txt = f" | NOAA AR {meta['noaa_ars']}" if meta.get("noaa_ars") else ""
        ax.text(
            0.02, 0.98,
            f"HMI SHARP HARP {meta.get('harpnum')}{ar_txt} [JSOC FITS]",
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


def acquire_sharp_patch_plate(
    output_dir: str | Path,
    fits_cache_dir: str | Path,
    *,
    jsoc_email: str,
    active_regions: Sequence[Dict[str, Any]] = (),
    segment: str = "Bp",
) -> Tuple[Optional[Dict[str, Any]], Dict[str, Any]]:
    """Fetch and render the latest JSOC SHARP active-region magnetic patch without slicing."""
    email = jsoc_email.strip()
    if not email:
        return None, {"available": False, "reason": "JSOC_EMAIL not configured"}
    try:
        from astropy.time import Time  # type: ignore[import-not-found]
        import astropy.units as u  # type: ignore[import-not-found]
        from sunpy.net import Fido, attrs as a  # type: ignore[import-not-found]
    except Exception as exc:
        return None, {"available": False, "reason": f"SunPy/astropy unavailable ({type(exc).__name__})"}

    end = Time.now()
    chosen: Optional[Dict[str, Any]] = None
    chosen_series = ""
    for series, hours, sample_h in (
        ("hmi.sharp_cea_720s_nrt", 6, 1),
        ("hmi.sharp_cea_720s", 120, 6),
    ):
        try:
            res = Fido.search(
                a.Time(end - hours * u.hour, end),
                a.Sample(sample_h * u.hour),
                a.jsoc.Series(series),
                a.jsoc.Notify(email),
                a.jsoc.Segment(segment),
            )
            if _fido_file_count(res) > 0:
                chosen = _select_best_sharp_record(res, active_regions)
                if chosen is not None:
                    chosen_series = series
                    break
        except Exception:
            continue

    if chosen is None:
        return None, {"available": False, "reason": "No SHARP patch found in JSOC window"}

    try:
        t_lat = Time(chosen["t_rec_dt"])
        narrow = Fido.search(
            a.Time(t_lat - 30 * u.second, t_lat + 30 * u.second),
            a.jsoc.Series(chosen_series),
            a.jsoc.PrimeKey("HARPNUM", int(chosen["harpnum"])),
            a.jsoc.Notify(email),
            a.jsoc.Segment(segment),
        )
        if not (1 <= _fido_file_count(narrow) <= 2):
            return None, {"available": False, "reason": "SHARP narrow re-query returned ambiguous count"}

        fits_dir = Path(fits_cache_dir) / "sharp"
        fits_dir.mkdir(parents=True, exist_ok=True)
        dl = _build_fast_parfive_downloader(total_s=45.0, connect_s=10.0)
        fetch_kw: Dict[str, Any] = {"path": str(fits_dir / "{file}"), "progress": False}
        if dl is not None:
            fetch_kw["downloader"] = dl
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", message=".*not the main thread.*", module="parfive.*")
            fetched = Fido.fetch(narrow, **fetch_kw)
        if not fetched:
            return None, {"available": False, "reason": "SHARP Fido.fetch returned no file"}

        dest_png = Path(output_dir) / "sdo_hmi_sharp.png"
        obs_iso = _render_sharp_fits(Path(str(fetched[0])), dest_png, chosen)
        plate = {
            "key": "sdo_hmi_sharp",
            "title": f"SDO/HMI SHARP Vector Patch (HARP {chosen['harpnum']})",
            "filename": "sdo_hmi_sharp.png",
            "staged_path": str(dest_png),
            "relative_path": "images/sdo_hmi_sharp.png",
            "category": "sdo",
            "section": "imagery",
            "caption": "Cylindrical equal-area active-region magnetic field patch via JSOC SHARP.",
            "source": f"SunPy Fido / JSOC ({chosen_series})",
            "observation_time_utc": obs_iso,
            "context_only": True,
            "method": "sunpy_jsoc_sharp",
        }
        meta = {
            "available": True,
            "series": chosen_series,
            "harpnum": chosen["harpnum"],
            "noaa_ars": chosen.get("noaa_ars"),
            "car_rot": chosen.get("car_rot"),
            "usflux": chosen.get("usflux"),
            "totusjz": chosen.get("totusjz"),
            "totpot": chosen.get("totpot"),
            "meangam": chosen.get("meangam"),
            "meanjzh": chosen.get("meanjzh"),
            "meanalp": chosen.get("meanalp"),
            "meanshr": chosen.get("meanshr"),
            "r_value": chosen.get("r_value"),
            "absnjzh": chosen.get("absnjzh"),
            "evolution_window_hours": chosen.get("evolution_window_hours"),
            "d_meanshr_deg_per_hr": chosen.get("d_meanshr_deg_per_hr"),
            "d_meangam_deg_per_hr": chosen.get("d_meangam_deg_per_hr"),
            "d_usflux_pct_per_hr": chosen.get("d_usflux_pct_per_hr"),
            "pil_diagnostics": chosen.get("pil_diagnostics"),
            "observation_time_utc": obs_iso,
        }
        return plate, meta
    except Exception as exc:
        return None, {"available": False, "reason": f"{type(exc).__name__}: {exc}"}
