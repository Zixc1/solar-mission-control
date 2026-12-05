"""HMI Carrington CEA and rigid-Carrington Postel (ARC) map reprojection (context-only)."""

from __future__ import annotations

from datetime import timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from solar_mission_control.providers.sunpy.cutout import pick_target_active_region


def find_latest_hmi_magnetogram_fits(fits_cache_dir: str | Path) -> Optional[Path]:
    """Return the newest cached full-disk HMI magnetogram FITS file, excluding SHARP/CEA/cutout files."""
    root = Path(fits_cache_dir)
    if not root.is_dir():
        return None
    candidates: List[Path] = []
    for ext in ("*.fits", "*.fts"):
        for path in root.glob(ext):
            if not path.is_file():
                continue
            low = path.name.lower()
            if "hmi" not in low:
                continue
            if any(excl in low for excl in ("sharp", "cea", "cutout")):
                continue
            if any(tok in low for tok in ("magnetogram", "m_45s", "los")):
                candidates.append(path)
    if not candidates:
        return None
    return max(candidates, key=lambda p: p.stat().st_mtime)


def build_hmi_cea_header(smap: Any, *, shape: Tuple[int, int] = (512, 1024)) -> Any:
    """Build a Carrington Cylindrical Equal-Area (CEA) WCS header for a solar map."""
    from sunpy.map.header_helper import make_heliographic_header  # type: ignore[import-not-found]

    return make_heliographic_header(
        smap.date,
        smap.observer_coordinate,
        shape,
        frame="carrington",
        projection_code="CEA",
    )


def build_ar_postel_header(
    origin_coord: Any,
    *,
    shape: Tuple[int, int] = (512, 512),
    scale_deg_per_pix: float = 0.04,
) -> Any:
    """Build a Postel (azimuthal equidistant, ARC) WCS header centered on ``origin_coord``."""
    import astropy.units as u  # type: ignore[import-not-found]
    import sunpy.map  # type: ignore[import-not-found]

    return sunpy.map.make_fitswcs_header(
        shape,
        origin_coord,
        scale=[scale_deg_per_pix, scale_deg_per_pix] * u.deg / u.pix,
        projection_code="ARC",
    )


def derotate_maps_carrington_postel(
    maps: Sequence[Any],
    origin_hgc: Any,
    *,
    shape: Tuple[int, int] = (512, 512),
    scale_deg_per_pix: float = 0.04,
) -> List[Any]:
    """Reproject maps onto a single rigid-Carrington Postel (ARC) header."""
    from sunpy.coordinates import propagate_with_solar_surface  # type: ignore[import-not-found]

    out_header = build_ar_postel_header(origin_hgc, shape=shape, scale_deg_per_pix=scale_deg_per_pix)
    out_maps: List[Any] = []
    with propagate_with_solar_surface(rotation_model="rigid"):
        for smap in maps:
            out_maps.append(smap.reproject_to(out_header))
    return out_maps


_HELIOVIEWER_HMI_MAG_SOURCE_ID = 19


def _render_reprojected_hmi_png(
    rmap: Any,
    dest_png: Path,
    badge: str,
    obs_iso: str,
    *,
    grid_spacing_deg: float,
    figsize: Tuple[float, float] = (8.0, 8.0),
    is_jp2: bool = False,
) -> None:
    """Render a reprojected HMI map to a clean dark-theme PNG."""
    import matplotlib
    matplotlib.use("Agg", force=True)
    import matplotlib.colors as mcolors
    import matplotlib.pyplot as plt
    try:
        import astropy.units as u  # type: ignore[import-not-found]
    except Exception:
        u = None

    try:
        import sunpy.visualization.colormaps  # noqa: F401  # type: ignore[import-not-found]
    except Exception:
        pass

    def _strip_coords_axes(coords: Any) -> None:
        if coords is None:
            return
        for c in coords:
            try:
                c.set_axislabel("")
                c.set_ticks_visible(False)
                c.set_ticklabel_visible(False)
            except Exception:
                pass

    dest_png.parent.mkdir(parents=True, exist_ok=True)
    fig = plt.figure(figsize=figsize, dpi=135, facecolor="#050b14")
    try:
        ax = fig.add_subplot(projection=rmap)
        ax.set_facecolor("#0b1322")
        cmap_obj = None
        for cmap_name in ("hmimag", "gray"):
            try:
                cmap_obj = matplotlib.colormaps[cmap_name].copy()
                break
            except Exception:
                try:
                    cmap_obj = plt.get_cmap(cmap_name).copy()
                    break
                except Exception:
                    continue
        plot_kwargs: Dict[str, Any] = {}
        if cmap_obj is not None:
            if hasattr(cmap_obj, "with_extremes"):
                cmap_obj = cmap_obj.with_extremes(bad="#0b1322")
            else:
                cmap_obj.set_bad("#0b1322")
            plot_kwargs["cmap"] = cmap_obj
        else:
            plot_kwargs["cmap"] = "hmimag"
        if is_jp2:
            plot_kwargs["norm"] = mcolors.Normalize(vmin=0.0, vmax=255.0)
        rmap.plot(axes=ax, **plot_kwargs)
        overlay = None
        try:
            spacing = grid_spacing_deg * u.deg if u is not None else grid_spacing_deg
            overlay = rmap.draw_grid(
                axes=ax,
                grid_spacing=spacing,
                color="#38bdf8",
                alpha=0.35,
            )
        except Exception:
            pass
        ax.set_title("")
        try:
            ax.set_xlabel("")
            ax.set_ylabel("")
        except Exception:
            pass
        try:
            _strip_coords_axes(getattr(ax, "coords", None))
            _strip_coords_axes(overlay)
            if hasattr(ax, "coords") and hasattr(ax.coords, "frame"):
                ax.coords.frame.set_color("#1e293b")
        except Exception:
            ax.set_axis_off()
        ax.text(
            0.02,
            0.98,
            badge,
            transform=ax.transAxes,
            ha="left",
            va="top",
            fontsize=9.5,
            color="#f8fafc",
            weight="bold",
            bbox=dict(boxstyle="round,pad=0.3", facecolor="#050b14", edgecolor="#38bdf8", alpha=0.82),
        )
        ax.text(
            0.02,
            0.02,
            f"Obs: {obs_iso[:19].replace('T', ' ')} UTC",
            transform=ax.transAxes,
            ha="left",
            va="bottom",
            fontsize=9,
            color="#e2e8f0",
            bbox=dict(boxstyle="round,pad=0.25", facecolor="#050b14", edgecolor="#64748b", alpha=0.82),
        )
        fig.subplots_adjust(left=0.02, right=0.98, top=0.98, bottom=0.02)
        fig.savefig(str(dest_png), dpi=135, facecolor="#050b14")
    finally:
        plt.close(fig)


def _fetch_hmi_magnetogram_fits_fallback(
    fits_cache_dir: Path,
    *,
    jsoc_email: str = "",
) -> Optional[Path]:
    """Download an HMI magnetogram FITS file (even if >24h old) for context reprojection."""
    try:
        import warnings
        from astropy.time import Time  # type: ignore[import-not-found]
        import astropy.units as u  # type: ignore[import-not-found]
        from sunpy.net import Fido, attrs as a  # type: ignore[import-not-found]
        from solar_mission_control.providers.sunpy.imagery import (
            _build_fast_parfive_downloader,
            _fido_file_count,
            _latest_fido_slice,
            _search_jsoc_single_latest,
        )

        end = Time.now()
        selected = None
        for hours, sample_min in ((24, 45), (72, 120)):
            try:
                res = Fido.search(
                    a.Time(end - hours * u.hour, end),
                    a.Instrument.hmi,
                    a.Physobs.los_magnetic_field,
                    a.Sample(sample_min * u.minute),
                )
                if _fido_file_count(res):
                    selected = _latest_fido_slice(res)
                    if selected is not None:
                        break
            except Exception:
                continue

        if selected is None and jsoc_email.strip():
            for series, hours, sample_min in (
                ("hmi.M_45s_nrt", 6, 45),
                ("hmi.M_45s", 120, 180),
            ):
                try:
                    selected = _search_jsoc_single_latest(
                        Fido,
                        a,
                        u,
                        Time,
                        series=series,
                        segment="magnetogram",
                        hours=hours,
                        sample_min=sample_min,
                        end=end,
                        jsoc_email=jsoc_email.strip(),
                    )
                    if selected is not None:
                        break
                except Exception:
                    continue

        if selected is None:
            return None

        fits_cache_dir.mkdir(parents=True, exist_ok=True)
        dl = _build_fast_parfive_downloader()
        fetch_kw: Dict[str, Any] = {"path": str(fits_cache_dir / "{file}"), "progress": False}
        if dl is not None:
            fetch_kw["downloader"] = dl
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", message=".*not the main thread.*", module="parfive.*")
            fetched = Fido.fetch(selected, **fetch_kw)
        if fetched:
            cand = Path(str(fetched[0]))
            if cand.is_file():
                return cand
    except Exception:
        return None
    return None


def acquire_hmi_reprojection_plates(
    output_dir: str | Path,
    fits_cache_dir: str | Path,
    *,
    hmi_fits_path: Optional[str | Path] = None,
    active_regions: Sequence[Dict[str, Any]] = (),
    network_enabled: bool = False,
    jsoc_email: str = "",
    timeout_seconds: int = 20,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Reproject a full-disk HMI magnetogram (cached FITS, Helioviewer JP2, or FITS fallback) to CEA & ARC."""
    cache_dir = Path(fits_cache_dir)
    source_path: Optional[Path] = None
    source_kind = "fits"

    if hmi_fits_path is not None:
        cand = Path(hmi_fits_path)
        if cand.is_file():
            source_path = cand
    if source_path is None:
        source_path = find_latest_hmi_magnetogram_fits(cache_dir)

    if source_path is None and network_enabled:
        try:
            from solar_mission_control.providers.sunpy.imagery import _download_helioviewer_jp2

            jp2_target = cache_dir / "sdo_hmi_magnetogram_reproject.jp2"
            jp2_path, _jp2_err = _download_helioviewer_jp2(
                _HELIOVIEWER_HMI_MAG_SOURCE_ID,
                jp2_target,
                timeout_seconds=timeout_seconds,
            )
            if jp2_path is not None and jp2_path.is_file():
                source_path = jp2_path
                source_kind = "helioviewer_jp2"
        except Exception:
            pass

    if source_path is None and network_enabled:
        fallback_fits = _fetch_hmi_magnetogram_fits_fallback(cache_dir, jsoc_email=jsoc_email)
        if fallback_fits is not None and fallback_fits.is_file():
            source_path = fallback_fits
            source_kind = "fits"

    if source_path is None:
        return [], {"available": False, "reason": "No cached full-disk HMI magnetogram FITS available"}

    try:
        from astropy.coordinates import SkyCoord  # type: ignore[import-not-found]
        import astropy.units as u  # type: ignore[import-not-found]
        from sunpy.coordinates import frames, propagate_with_solar_surface  # type: ignore[import-not-found]
        from solar_mission_control.providers.sunpy.imagery import (
            _load_sunpy_map,
            _quiet_sunpy_map_metadata,
        )
    except Exception as exc:
        return [], {"available": False, "reason": f"Missing optional dependency: {type(exc).__name__}: {exc}"}

    try:
        with _quiet_sunpy_map_metadata():
            smap = _load_sunpy_map(source_path)
        obs_dt = smap.date.to_datetime(timezone.utc)
        if obs_dt.tzinfo is None:
            obs_dt = obs_dt.replace(tzinfo=timezone.utc)
        obs_iso = obs_dt.isoformat()
    except Exception as exc:
        return [], {"available": False, "reason": f"{type(exc).__name__}: {exc}"}

    is_jp2 = source_kind == "helioviewer_jp2"
    cea_badge = (
        "SDO/HMI Carrington CEA Map [SunPy Reproject / HV JP2]"
        if is_jp2
        else "SDO/HMI Carrington CEA Map [SunPy Reproject]"
    )
    cea_source = (
        "SunPy Reproject / Helioviewer HMI JP2 Carrington CEA"
        if is_jp2
        else "SunPy Reproject / HMI Carrington CEA"
    )
    postel_source = (
        "SunPy Reproject / Helioviewer HMI JP2 Postel ARC (Rigid Carrington)"
        if is_jp2
        else "SunPy Reproject / HMI Postel ARC (Rigid Carrington)"
    )

    out_dir = Path(output_dir)
    plates: List[Dict[str, Any]] = []
    projection_codes: List[str] = []
    cea_ok = False
    postel_ok = False
    cea_err: Optional[str] = None
    postel_err: Optional[str] = None

    try:
        cea_header = build_hmi_cea_header(smap, shape=(512, 1024))
        cea_map = smap.reproject_to(cea_header)
        cea_png = out_dir / "sdo_hmi_carrington_cea.png"
        _render_reprojected_hmi_png(
            cea_map,
            cea_png,
            cea_badge,
            obs_iso,
            grid_spacing_deg=30.0,
            figsize=(9.6, 5.4),
            is_jp2=is_jp2,
        )
        cea_ok = True
        projection_codes.append("CEA")
        plates.append({
            "key": "sdo_hmi_carrington_cea",
            "title": "SDO/HMI Carrington CEA Map",
            "caption": "Full-disk HMI line-of-sight magnetogram reprojected to Carrington Cylindrical Equal-Area (CEA).",
            "category": "sdo",
            "source": cea_source,
            "method": "sunpy_hmi_cea",
            "observation_time_utc": obs_iso,
            "filename": "sdo_hmi_carrington_cea.png",
            "staged_path": str(cea_png),
        })
    except Exception as exc:
        cea_err = f"{type(exc).__name__}: {exc}"

    ar_label, lat_deg, lon_deg = pick_target_active_region(active_regions)
    ar_name = ar_label or "Disk Center"
    hgc_lon: Optional[float] = None
    hgc_lat: Optional[float] = None
    try:
        origin_hgs = SkyCoord(
            lon_deg * u.deg,
            lat_deg * u.deg,
            frame=frames.HeliographicStonyhurst,
            obstime=smap.date,
            observer=smap.observer_coordinate,
        )
        origin_hgc = origin_hgs.transform_to(
            frames.HeliographicCarrington(obstime=smap.date, observer=smap.observer_coordinate)
        )
        hgc_lon = round(float(origin_hgc.lon.to_value(u.deg)), 3)
        hgc_lat = round(float(origin_hgc.lat.to_value(u.deg)), 3)
        postel_header = build_ar_postel_header(origin_hgc, shape=(512, 512), scale_deg_per_pix=0.04)
        with propagate_with_solar_surface(rotation_model="rigid"):
            postel_map = smap.reproject_to(postel_header)
        postel_png = out_dir / "sdo_hmi_ar_postel.png"
        postel_badge = (
            f"SDO/HMI Postel ARC ({ar_name}) [SunPy Rigid Carrington / HV JP2]"
            if is_jp2
            else f"SDO/HMI Postel ARC ({ar_name}) [SunPy Rigid Carrington]"
        )
        _render_reprojected_hmi_png(
            postel_map,
            postel_png,
            postel_badge,
            obs_iso,
            grid_spacing_deg=5.0,
            is_jp2=is_jp2,
        )
        postel_ok = True
        projection_codes.append("ARC")
        plates.append({
            "key": "sdo_hmi_ar_postel",
            "title": f"SDO/HMI Postel ARC ({ar_name})",
            "caption": "Active-region Postel (ARC) projection centered in rigid Carrington coordinates.",
            "category": "sdo",
            "source": postel_source,
            "method": "sunpy_hmi_postel",
            "observation_time_utc": obs_iso,
            "filename": "sdo_hmi_ar_postel.png",
            "staged_path": str(postel_png),
        })
    except Exception as exc:
        postel_err = f"{type(exc).__name__}: {exc}"

    meta: Dict[str, Any] = {
        "available": bool(cea_ok or postel_ok),
        "cea_available": cea_ok,
        "postel_available": postel_ok,
        "target_ar": ar_name,
        "carrington_lon_deg": hgc_lon,
        "carrington_lat_deg": hgc_lat,
        "projection_codes": projection_codes,
        "rotation_model": "rigid",
        "source_input": source_kind,
        "source_fits": source_path.name,
    }
    if cea_err:
        meta["cea_error"] = cea_err
    if postel_err:
        meta["postel_error"] = postel_err
    return plates, meta
