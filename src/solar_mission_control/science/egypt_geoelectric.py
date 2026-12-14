"""Egypt 1-minute 1D layered magnetotelluric (MT) geoelectric field screening model & map renderer.

Experimental screening model (context-only, excluded from operational risk weights).
Uses Wait (1954) recursive 1D layered-Earth impedance over 5 Egyptian geological conductivity
provinces driven by live regional INTERMAGNET 1-minute magnetometer data (or local MLT/ABS CSV).
"""

from __future__ import annotations

import math
from datetime import timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from solar_mission_control.core.clock import ensure_utc
from solar_mission_control.processing.timestamps import parse_utc_timestamp
from solar_mission_control.providers.intermagnet.hapi import fetch_regional_magnetometer

MU_0 = 4.0 * math.pi * 1.0e-7

EGYPT_CONDUCTIVITY_PROVINCES: Dict[str, Dict[str, Any]] = {
    "nile_delta": {
        "label": "Nile Delta & North Coast",
        "thicknesses_m": (4_000.0, 12_000.0, 20_000.0),
        "resistivities_ohm_m": (5.0, 30.0, 200.0, 50.0),
        "center_lat": 30.8,
        "center_lon": 31.1,
    },
    "western_desert": {
        "label": "Western Desert Platform",
        "thicknesses_m": (3_000.0, 15_000.0, 20_000.0),
        "resistivities_ohm_m": (25.0, 150.0, 500.0, 80.0),
        "center_lat": 26.8,
        "center_lon": 27.3,
    },
    "nile_valley_upper": {
        "label": "Upper Egypt / Aswan (500 kV)",
        "thicknesses_m": (500.0, 18_000.0, 18_000.0),
        "resistivities_ohm_m": (100.0, 1000.0, 300.0, 70.0),
        "center_lat": 26.2,
        "center_lon": 31.8,
    },
    "sinai_north": {
        "label": "Northern Sinai Basin",
        "thicknesses_m": (3_000.0, 12_000.0, 20_000.0),
        "resistivities_ohm_m": (15.0, 150.0, 300.0, 60.0),
        "center_lat": 30.5,
        "center_lon": 33.7,
    },
    "arabian_nubian_shield": {
        "label": "Eastern Desert & Sinai (Shield)",
        "thicknesses_m": (10_000.0, 15_000.0, 15_000.0),
        "resistivities_ohm_m": (800.0, 1500.0, 400.0, 60.0),
        "center_lat": 25.5,
        "center_lon": 34.3,
    },
}

# Simplified Egypt national boundary (lon_E, lat_N): mainland + Sinai
_EGYPT_MAINLAND_POLY: Tuple[Tuple[float, float], ...] = (
    (25.0, 31.65), (27.2, 31.35), (29.9, 31.22), (31.2, 31.55), (32.3, 31.26),
    (32.55, 29.95), (33.0, 28.5), (34.4, 26.1), (35.5, 24.0), (36.85, 22.0),
    (25.0, 22.0), (25.0, 31.65),
)
_SINAI_POLY: Tuple[Tuple[float, float], ...] = (
    (32.32, 31.25), (34.25, 31.32), (34.90, 29.50), (34.25, 27.75),
    (33.30, 28.45), (32.55, 29.95), (32.32, 31.25),
)

_NILE_PATH: Tuple[Tuple[float, float], ...] = (
    (31.2, 22.1), (32.88, 24.09), (32.64, 25.69), (32.27, 26.15), (31.18, 27.18),
    (31.10, 29.07), (31.24, 30.05),
)

# EETC 500 kV backbone corridors (Aswan -> Cairo -> Alex / Suez)
_EETC_500KV_LINES: Tuple[Tuple[Tuple[float, float], ...], ...] = (
    ((32.88, 24.09), (32.27, 26.15), (31.18, 27.18), (31.10, 29.07), (30.89, 29.52), (31.24, 30.05), (29.92, 31.20)),
    ((31.24, 30.05), (32.55, 29.97)),
)

_EGYPT_MARKERS: Tuple[Tuple[str, float, float, int, int], ...] = (
    ("Alexandria", 29.92, 31.20, -34, -16),
    ("Cairo / MLT", 31.24, 30.05, -70, -6),
    ("Suez", 32.55, 29.97, 8, -6),
    ("Assiut", 31.18, 27.18, -44, -6),
    ("Luxor", 32.64, 25.69, 7, -6),
    ("Aswan / ABS", 32.88, 24.09, -74, -6),
    ("Sharm", 34.33, 27.92, 7, -6),
)


def wait_1d_impedance(
    freqs_hz: np.ndarray,
    thicknesses_m: Sequence[float],
    resistivities_ohm_m: Sequence[float],
) -> np.ndarray:
    """Compute Wait (1954) recursive 1D layered-Earth surface impedance Z(f) [Ohm]."""
    if len(resistivities_ohm_m) != len(thicknesses_m) + 1:
        raise ValueError("resistivities_ohm_m must have len(thicknesses_m) + 1 entries")
    omega = 2.0 * math.pi * np.asarray(freqs_hz, dtype=np.float64)
    z_out = np.zeros(omega.shape, dtype=np.complex128)
    nz = omega > 0.0
    if not np.any(nz):
        return z_out

    w = omega[nz]
    rho_n = float(resistivities_ohm_m[-1])
    z_eff = np.sqrt(1j * w * MU_0 * rho_n)

    for h_k, rho_k in zip(reversed(thicknesses_m), reversed(resistivities_ohm_m[:-1])):
        z_k = np.sqrt(1j * w * MU_0 * float(rho_k))
        gamma_k = np.sqrt(1j * w * MU_0 / float(rho_k))
        refl = (z_k - z_eff) / (z_k + z_eff)
        exp_term = np.exp(-2.0 * gamma_k * float(h_k))
        z_eff = z_k * (1.0 - refl * exp_term) / (1.0 + refl * exp_term)

    z_out[nz] = z_eff
    return z_out


def _interp_nonfinite(arr: np.ndarray) -> np.ndarray:
    """Linearly fill any NaN/Inf samples in a 1D array."""
    finite = np.isfinite(arr)
    if np.all(finite):
        return arr
    if not np.any(finite):
        return np.zeros_like(arr)
    idx = np.arange(len(arr))
    return np.interp(idx, idx[finite], arr[finite])


def regularize_1m_series(
    timestamps: Sequence[str],
    bx_nt: Sequence[float],
    by_nt: Sequence[float],
    *,
    max_gap_minutes: int = 10,
) -> Tuple[np.ndarray, np.ndarray]:
    """Place (Bx, By) onto a uniform 1-min grid, linearly interpolating short gaps (<= max_gap_minutes)."""
    if len(timestamps) < 2 or len(timestamps) != len(bx_nt) or len(timestamps) != len(by_nt):
        return _interp_nonfinite(np.asarray(bx_nt, dtype=np.float64)), _interp_nonfinite(np.asarray(by_nt, dtype=np.float64))

    parsed: List[Tuple[int, float, float]] = []
    for ts_raw, bx_v, by_v in zip(timestamps, bx_nt, by_nt):
        dt = parse_utc_timestamp(ts_raw)
        if dt is None or not (math.isfinite(float(bx_v)) and math.isfinite(float(by_v))):
            continue
        minute_idx = int(round(ensure_utc(dt).timestamp() / 60.0))
        parsed.append((minute_idx, float(bx_v), float(by_v)))

    if len(parsed) < 2:
        return _interp_nonfinite(np.asarray(bx_nt, dtype=np.float64)), _interp_nonfinite(np.asarray(by_nt, dtype=np.float64))

    parsed.sort(key=lambda item: item[0])
    # If the tail has a long gap (> max_gap_minutes), keep only the contiguous recent segment
    start_pos = 0
    for i in range(1, len(parsed)):
        if parsed[i][0] - parsed[i - 1][0] > max_gap_minutes:
            start_pos = i
    seg = parsed[start_pos:]
    if len(seg) < 8:
        return _interp_nonfinite(np.asarray(bx_nt, dtype=np.float64)), _interp_nonfinite(np.asarray(by_nt, dtype=np.float64))

    m0 = seg[0][0]
    m1 = seg[-1][0]
    grid_idx = np.arange(m0, m1 + 1, dtype=np.float64)
    obs_idx = np.array([item[0] for item in seg], dtype=np.float64)
    obs_bx = np.array([item[1] for item in seg], dtype=np.float64)
    obs_by = np.array([item[2] for item in seg], dtype=np.float64)
    return np.interp(grid_idx, obs_idx, obs_bx), np.interp(grid_idx, obs_idx, obs_by)


def compute_1d_geoelectric_timeseries(
    bx_nt: Sequence[float],
    by_nt: Sequence[float],
    *,
    dt_seconds: float = 60.0,
    thicknesses_m: Sequence[float],
    resistivities_ohm_m: Sequence[float],
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Compute Ex, Ey, |E| [mV/km] from 1-min (Bx, By) [nT] via 1D MT FFT transfer."""
    bx = _interp_nonfinite(np.asarray(bx_nt, dtype=np.float64))
    by = _interp_nonfinite(np.asarray(by_nt, dtype=np.float64))
    n = len(bx)
    if n < 8 or len(by) != n:
        return np.zeros(n), np.zeros(n), np.zeros(n)

    bx = bx - np.mean(bx)
    by = by - np.mean(by)

    # Constant-edge pad + gentle cosine taper on extended pad only to prevent wraparound without muting t_now
    pad_n = 30
    ext = 2 * pad_n
    bx_pad = np.pad(bx, (pad_n, pad_n), mode="edge")
    by_pad = np.pad(by, (pad_n, pad_n), mode="edge")
    taper = 0.5 * (1.0 - np.cos(np.pi * np.arange(pad_n) / max(1, pad_n - 1)))
    bx_pad[:pad_n] *= taper
    by_pad[:pad_n] *= taper
    bx_pad[-pad_n:] *= taper[::-1]
    by_pad[-pad_n:] *= taper[::-1]

    m = len(bx_pad)
    freqs = np.fft.rfftfreq(m, d=float(dt_seconds))
    z_f = wait_1d_impedance(freqs, thicknesses_m, resistivities_ohm_m)

    # E_x(w) = +(Z/mu0) * B_y(w), E_y(w) = -(Z/mu0) * B_x(w); 1 nT * 1 (Ohm/mu0) -> 1e-3 mV/km
    scale = (z_f / MU_0) * 1.0e-3
    ex_full = np.fft.irfft(scale * np.fft.rfft(by_pad), n=m)
    ey_full = np.fft.irfft(-scale * np.fft.rfft(bx_pad), n=m)

    ex = ex_full[pad_n : pad_n + n]
    ey = ey_full[pad_n : pad_n + n]
    emag = np.hypot(ex, ey)
    return ex, ey, emag


def assess_egypt_geoelectric(mag_data: Dict[str, Any]) -> Dict[str, Any]:
    """Run 1D MT screening across Egypt's 5 geological provinces from live magnetometer data."""
    if not mag_data or not mag_data.get("available"):
        return {
            "available": False,
            "context_only": True,
            "excluded_from_risk": True,
            "reason": str((mag_data or {}).get("reason") or "Regional magnetometer unavailable"),
        }
    bx = mag_data.get("bx_nt") or []
    by = mag_data.get("by_nt") or []
    if len(bx) < 30 or len(by) != len(bx):
        return {
            "available": False,
            "context_only": True,
            "excluded_from_risk": True,
            "reason": "Insufficient 1-minute magnetometer samples",
        }

    timestamps = mag_data.get("timestamps") or []
    if len(timestamps) == len(bx):
        bx_arr, by_arr = regularize_1m_series(timestamps, bx, by, max_gap_minutes=10)
    else:
        bx_arr = _interp_nonfinite(np.asarray(bx, dtype=np.float64))
        by_arr = _interp_nonfinite(np.asarray(by, dtype=np.float64))
    db_dt = np.hypot(np.diff(bx_arr), np.diff(by_arr))
    db_dt_latest = float(db_dt[-1]) if len(db_dt) else 0.0
    db_dt_peak = float(np.max(db_dt)) if len(db_dt) else 0.0

    provinces_out: Dict[str, Dict[str, Any]] = {}
    for p_key, spec in EGYPT_CONDUCTIVITY_PROVINCES.items():
        ex, ey, emag = compute_1d_geoelectric_timeseries(
            bx_arr,
            by_arr,
            dt_seconds=60.0,
            thicknesses_m=spec["thicknesses_m"],
            resistivities_ohm_m=spec["resistivities_ohm_m"],
        )
        provinces_out[p_key] = {
            "label": spec["label"],
            "latest_e_mv_km": round(float(emag[-1]), 2),
            "peak_6h_e_mv_km": round(float(np.max(emag)), 2),
            "latest_ex_mv_km": round(float(ex[-1]), 2),
            "latest_ey_mv_km": round(float(ey[-1]), 2),
        }

    peak_latest = max(v["latest_e_mv_km"] for v in provinces_out.values())
    peak_6h = max(v["peak_6h_e_mv_km"] for v in provinces_out.values())
    return {
        "available": True,
        "context_only": True,
        "excluded_from_risk": True,
        "model_type": "1D_layered_plane_wave_MT_screening",
        "station_code": mag_data.get("station_code"),
        "station_name": mag_data.get("station_name"),
        "is_local_egypt": bool(mag_data.get("is_local_egypt")),
        "observation_time_utc": mag_data.get("latest_timestamp"),
        "age_seconds": mag_data.get("age_seconds"),
        "sample_count": len(bx_arr),
        "db_dt_latest_nt_per_min": round(db_dt_latest, 2),
        "db_dt_peak_6h_nt_per_min": round(db_dt_peak, 2),
        "peak_e_latest_mv_km": round(peak_latest, 2),
        "peak_e_6h_mv_km": round(peak_6h, 2),
        "coastal_effect_note": (
            "1D layered model assumes lateral homogeneity; Red Sea, Gulf of Suez & "
            "Mediterranean coasts can amplify perpendicular E-fields by ~2x-5x."
        ),
        "provinces": provinces_out,
    }


def _log_mv_to_rgb(e_grid: np.ndarray) -> np.ndarray:
    """Map mV/km grid via log10 [0.1..10000] onto NOAA-style indigo->blue->cyan->yellow->red RGB."""
    stops = np.array([-1.0, 0.0, 1.0, 2.0, 3.0, 4.0], dtype=np.float32)  # 0.1 .. 10,000 mV/km
    cols = np.array([
        [16, 24, 68],     # 0.1
        [29, 78, 216],    # 1
        [6, 182, 212],    # 10
        [250, 204, 21],   # 100
        [249, 115, 22],   # 1000
        [220, 38, 38],    # 10000
    ], dtype=np.float32)
    lv = np.clip(np.log10(np.maximum(e_grid, 0.05)), -1.0, 4.0)
    rgb = np.zeros(e_grid.shape + (3,), dtype=np.uint8)
    for ch in range(3):
        rgb[..., ch] = np.clip(np.interp(lv, stops, cols[:, ch]), 0, 255).astype(np.uint8)
    return rgb


def render_egypt_geoelectric_plate(
    assessment: Dict[str, Any],
    output_dir: Path,
) -> Optional[Dict[str, Any]]:
    """Render a 768x720 dark-ops Egypt 1-min 1D MT screening map PNG."""
    try:
        from PIL import Image, ImageDraw  # type: ignore[import-not-found]
    except ImportError:
        return None
    if not assessment or not assessment.get("available"):
        return None
    provs = assessment.get("provinces") or {}
    if not provs:
        return None

    output_dir.mkdir(parents=True, exist_ok=True)
    w, h = 768, 720
    lon_min, lon_max = 24.0, 37.2
    lat_min, lat_max = 21.1, 32.3
    pad_top, pad_bot = 52, 76

    def _xy(lon: float, lat: float) -> Tuple[float, float]:
        x = ((lon - lon_min) / (lon_max - lon_min)) * (w - 32) + 16
        y = ((lat_max - lat) / (lat_max - lat_min)) * (h - pad_top - pad_bot) + pad_top
        return x, y

    # 1. Rasterize Egypt mask using PIL
    mask_img = Image.new("L", (w, h), 0)
    m_draw = ImageDraw.Draw(mask_img)
    m_draw.polygon([_xy(lo, la) for lo, la in _EGYPT_MAINLAND_POLY], fill=255)
    m_draw.polygon([_xy(lo, la) for lo, la in _SINAI_POLY], fill=255)
    egypt_mask = np.asarray(mask_img) > 0

    # 2. Smooth inverse-distance province field across Egypt pixels
    yy, xx = np.mgrid[:h, :w]
    lon_grid = lon_min + ((xx - 16.0) / (w - 32.0)) * (lon_max - lon_min)
    lat_grid = lat_max - ((yy - pad_top) / (h - pad_top - pad_bot)) * (lat_max - lat_min)

    w_sum = np.zeros((h, w), dtype=np.float32)
    e_num = np.zeros((h, w), dtype=np.float32)
    for p_key, spec in EGYPT_CONDUCTIVITY_PROVINCES.items():
        val = float((provs.get(p_key) or {}).get("latest_e_mv_km") or 0.1)
        d2 = (lon_grid - spec["center_lon"]) ** 2 + (lat_grid - spec["center_lat"]) ** 2 + 0.45
        wt = 1.0 / (d2 * d2)
        w_sum += wt
        e_num += wt * val
    e_field = e_num / np.maximum(w_sum, 1e-6)

    rgb = _log_mv_to_rgb(e_field)
    # Dark ocean/neighbor backdrop outside Egypt
    bg = np.array([7, 12, 22], dtype=np.uint8)
    canvas = np.where(egypt_mask[..., None], rgb, bg)
    img = Image.fromarray(canvas, mode="RGB")
    draw = ImageDraw.Draw(img)

    # 3. Borders, Nile, EETC 500 kV lines, and city markers
    draw.line([_xy(lo, la) for lo, la in _EGYPT_MAINLAND_POLY], fill=(148, 163, 184), width=2)
    draw.line([_xy(lo, la) for lo, la in _SINAI_POLY], fill=(148, 163, 184), width=2)
    draw.line([_xy(lo, la) for lo, la in _NILE_PATH], fill=(56, 189, 248), width=2)
    for line_pts in _EETC_500KV_LINES:
        draw.line([_xy(lo, la) for lo, la in line_pts], fill=(253, 224, 71), width=2)

    for label, lo, la, dx, dy in _EGYPT_MARKERS:
        mx, my = _xy(lo, la)
        draw.ellipse([mx - 3, my - 3, mx + 3, my + 3], fill=(248, 250, 252), outline=(15, 23, 42))
        lx, ly = mx + dx, my + dy
        bbox = draw.textbbox((lx, ly), label)
        draw.rectangle([bbox[0] - 3, bbox[1] - 1, bbox[2] + 3, bbox[3] + 1], fill=(9, 14, 24))
        draw.text((lx, ly), label, fill=(241, 245, 249))

    # 4. Header & Readout
    st_code = str(assessment.get("station_code") or "?")
    st_name = str(assessment.get("station_name") or "INTERMAGNET")
    obs_utc = str(assessment.get("observation_time_utc") or "N/A")[:16].replace("T", " ")
    sh_val = (provs.get("arabian_nubian_shield") or {}).get("latest_e_mv_km", 0.0)
    nd_val = (provs.get("nile_delta") or {}).get("latest_e_mv_km", 0.0)
    db_dt = assessment.get("db_dt_latest_nt_per_min", 0.0)

    draw.rectangle([0, 0, w, pad_top - 2], fill=(9, 14, 24))
    draw.text((14, 8), "Egypt Geoelectric Field — 1-Min 1D MT Screening (mV/km)", fill=(248, 250, 252))
    draw.text(
        (14, 28),
        f"Peak (Shield): {sh_val:.2f} mV/km | Nile Delta: {nd_val:.2f} mV/km | |dB/dt|: {db_dt:.2f} nT/min | Mag: {st_code} ({obs_utc} UTC)",
        fill=(148, 163, 184),
    )

    # 5. Colorbar & Experimental Caveat Footer
    draw.rectangle([0, h - pad_bot + 2, w, h], fill=(9, 14, 24))
    bar_x0, bar_x1, bar_y0, bar_y1 = 20, w - 20, h - 62, h - 46
    bar_arr = np.linspace(-1.0, 4.0, bar_x1 - bar_x0, dtype=np.float32)[None, :]
    bar_rgb = _log_mv_to_rgb(10.0 ** bar_arr)
    bar_img = Image.fromarray(np.repeat(bar_rgb, bar_y1 - bar_y0, axis=0), mode="RGB")
    img.paste(bar_img, (bar_x0, bar_y0))
    draw.rectangle([bar_x0, bar_y0, bar_x1, bar_y1], outline=(148, 163, 184))
    for frac, lbl in ((0.0, "0.1"), (0.2, "1"), (0.4, "10"), (0.6, "100"), (0.8, "1,000"), (1.0, "10,000 mV/km")):
        tx = int(bar_x0 + frac * (bar_x1 - bar_x0))
        draw.text((max(12, min(w - 92, tx - 8)), bar_y1 + 4), lbl, fill=(203, 213, 225))

    draw.text(
        (14, h - 22),
        f"Yellow: EETC 500 kV corridor | Proxy: {st_code} ({st_name}) | EXPERIMENTAL 1D MT SCREENING (NOT MEASURED 3D MT)",
        fill=(251, 191, 36),
    )

    out_path = output_dir / "geoelectric_egypt.png"
    img.save(out_path, format="PNG")
    return {
        "key": "geoelectric_egypt",
        "title": "Egypt Geoelectric Field (1-Min 1D MT Screening, mV/km)",
        "caption": (
            f"Experimental 1D layered MT screening across 5 Egyptian geological provinces "
            f"(driven by live INTERMAGNET {st_code}; yellow = EETC 500 kV corridor; "
            f"1D model — Red Sea/Med coasts may amplify E ~2x-5x)."
        ),
        "category": "terrestrial",
        "source": f"INTERMAGNET ({st_code}) + 1D MT Screening Model",
        "method": "intermagnet_1d_mt_screening",
        "observation_time_utc": assessment.get("observation_time_utc"),
        "filename": out_path.name,
        "staged_path": str(out_path),
        "source_dimensions": f"{w} x {h}",
        "final_dimensions": f"{w} x {h}",
        "science_fill_percent": 75.0,
        "fallback_reason": None,
    }


def acquire_egypt_geoelectric_plate(
    output_dir: Path,
    *,
    timeout_seconds: float = 12.0,
    network_enabled: bool = True,
) -> Tuple[Optional[Dict[str, Any]], Dict[str, Any]]:
    """Fetch live INTERMAGNET regional magnetogram, compute Egypt 1D MT field, and render PNG plate."""
    mag = fetch_regional_magnetometer(
        hours_back=6,
        max_age_seconds=7200,
        timeout_seconds=timeout_seconds,
        network_enabled=network_enabled,
    )
    assessment = assess_egypt_geoelectric(mag)
    if not assessment.get("available"):
        return None, assessment
    plate = render_egypt_geoelectric_plate(assessment, output_dir)
    return plate, assessment
