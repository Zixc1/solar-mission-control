"""GOES-XRS isothermal flare temperature and emission measure (context-only)."""

from __future__ import annotations

import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from solar_mission_control.processing.timestamps import parse_utc_timestamp

DEFAULT_FLARE_LONG_THRESHOLD_W_M2 = 1e-6


def _to_float(val: Any) -> Optional[float]:
    if val is None or isinstance(val, bool):
        return None
    try:
        out = float(val)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(out):
        return None
    return out


def _to_iso_utc(val: Any) -> Optional[str]:
    if isinstance(val, datetime):
        dt = val if val.tzinfo is not None else val.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).isoformat()
    dt = parse_utc_timestamp(val)
    if dt is None:
        return None
    return dt.astimezone(timezone.utc).isoformat()


def summarize_goes_temp_em_rows(
    rows: Sequence[Dict[str, Any]],
    *,
    abundance: str = "coronal",
    threshold_w_m2: float = DEFAULT_FLARE_LONG_THRESHOLD_W_M2,
) -> Dict[str, Any]:
    """Summarize GOES-XRS isothermal temperature (MK) and emission measure (cm^-3) rows."""
    valid: List[Tuple[Optional[str], float, float]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        t_mk = _to_float(row.get("temperature"))
        em_cm3 = _to_float(row.get("emission_measure"))
        if t_mk is None or em_cm3 is None or t_mk <= 0.0 or em_cm3 <= 0.0:
            continue
        valid.append((_to_iso_utc(row.get("timestamp")), t_mk, em_cm3))

    base: Dict[str, Any] = {
        "available": False,
        "model": "White et al. (2005) / sunkit_instruments.goes_xrs",
        "abundance": str(abundance),
        "flare_threshold_w_m2": float(threshold_w_m2),
        "sample_count": len(valid),
        "peak_temperature_mk": None,
        "latest_temperature_mk": None,
        "peak_emission_measure_cm3": None,
        "latest_emission_measure_cm3": None,
        "peak_time_utc": None,
    }
    if not valid:
        return base

    peak_t_row = max(valid, key=lambda item: item[1])
    peak_em_row = max(valid, key=lambda item: item[2])
    latest_row = valid[-1]
    base.update({
        "available": True,
        "peak_temperature_mk": round(peak_t_row[1], 3),
        "latest_temperature_mk": round(latest_row[1], 3),
        "peak_emission_measure_cm3": peak_em_row[2],
        "latest_emission_measure_cm3": latest_row[2],
        "peak_time_utc": peak_t_row[0],
    })
    return base


def _render_goes_temp_em_plate(
    timestamps: Sequence[datetime],
    xrsa: Sequence[float],
    xrsb: Sequence[float],
    temp_mk: Sequence[float],
    em_cm3: Sequence[float],
    dest_png: Path,
    *,
    abundance: str,
) -> None:
    """Render a 3-panel GOES-XRS flux, temperature, and emission measure diagnostic plate."""
    import matplotlib
    matplotlib.use("Agg", force=True)
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt

    dest_png.parent.mkdir(parents=True, exist_ok=True)
    fig, (ax1, ax2, ax3) = plt.subplots(3, 1, sharex=True, figsize=(9.0, 7.5), dpi=135, facecolor="#050b14")
    try:
        for ax in (ax1, ax2, ax3):
            ax.set_facecolor("#0b1322")
            ax.tick_params(colors="#cbd5e1", labelsize=8.5)
            for spine in ax.spines.values():
                spine.set_color("#334155")
            ax.grid(True, linestyle="--", linewidth=0.5, color="#334155", alpha=0.6)

        ax1.semilogy(timestamps, xrsa, color="#38bdf8", linewidth=1.4, label="0.5-4.0 A (short)")
        ax1.semilogy(timestamps, xrsb, color="#f97316", linewidth=1.6, label="1.0-8.0 A (long)")
        for lvl, tag in ((1e-8, "A"), (1e-7, "B"), (1e-6, "C"), (1e-5, "M"), (1e-4, "X")):
            ax1.axhline(lvl, color="#475569", linewidth=0.6, linestyle=":")
            ax1.text(timestamps[-1], lvl, f" {tag}", color="#94a3b8", fontsize=7.5, va="center", ha="left")
        ax1.set_ylabel("Watts m^-2", color="#e2e8f0", fontsize=9)
        ax1.set_title(
            f"GOES-XRS Isothermal Flare Temperature & Emission Measure ({abundance})",
            color="#f8fafc",
            fontsize=10.5,
            weight="bold",
        )
        ax1.legend(loc="upper left", fontsize=8, facecolor="#050b14", edgecolor="#334155", labelcolor="#f8fafc")

        ax2.plot(timestamps, temp_mk, color="#facc15", linewidth=1.5, label="Temperature [MK]")
        ax2.set_ylabel("MK", color="#e2e8f0", fontsize=9)
        ax2.legend(loc="upper left", fontsize=8, facecolor="#050b14", edgecolor="#334155", labelcolor="#f8fafc")

        ax3.semilogy(timestamps, em_cm3, color="#34d399", linewidth=1.5, label="Emission Measure [1/cm^3]")
        ax3.set_ylabel("1 / cm^3", color="#e2e8f0", fontsize=9)
        ax3.legend(loc="upper left", fontsize=8, facecolor="#050b14", edgecolor="#334155", labelcolor="#f8fafc")
        ax3.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M\n%m-%d"))

        fig.tight_layout()
        fig.savefig(str(dest_png), dpi=135, facecolor="#050b14")
    finally:
        plt.close(fig)


def compute_goes_xrs_temperature_em(
    xray_records: Sequence[Any],
    output_dir: Optional[str | Path] = None,
    *,
    abundance: str = "coronal",
    min_long_flux_w_m2: float = DEFAULT_FLARE_LONG_THRESHOLD_W_M2,
) -> Tuple[Optional[Dict[str, Any]], Dict[str, Any]]:
    """Compute GOES-XRS isothermal temperature and emission measure via sunkit_instruments."""
    valid_pairs: List[Tuple[datetime, float, float]] = []
    for rec in xray_records:
        if isinstance(rec, dict):
            ts_raw = rec.get("timestamp")
            short_v = _to_float(rec.get("flux_short"))
            long_v = _to_float(rec.get("flux_long"))
        else:
            ts_raw = getattr(rec, "timestamp", None)
            short_v = _to_float(getattr(rec, "flux_short", None))
            long_v = _to_float(getattr(rec, "flux_long", None))
        dt = ts_raw if isinstance(ts_raw, datetime) else parse_utc_timestamp(ts_raw)
        if dt is None or short_v is None or long_v is None or short_v <= 0.0 or long_v <= 0.0:
            continue
        dt_utc = (dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)
        valid_pairs.append((dt_utc, short_v, long_v))

    valid_pairs.sort(key=lambda item: item[0])
    peak_long = max((p[2] for p in valid_pairs), default=None)
    flare_pairs = [p for p in valid_pairs if p[2] >= min_long_flux_w_m2]
    model_name = "White et al. (2005) / sunkit_instruments.goes_xrs"
    if len(flare_pairs) < 2:
        return None, {
            "available": False,
            "reason": "No flare-level GOES XRS flux (>= C1.0 / 1e-6 W/m^2) in window",
            "valid_pair_count": len(valid_pairs),
            "peak_flux_long_w_m2": peak_long,
            "flare_threshold_w_m2": float(min_long_flux_w_m2),
            "model": model_name,
        }

    try:
        import astropy.units as u  # type: ignore[import-not-found]
        import pandas as pd  # type: ignore[import-not-found]
        import sunpy.timeseries as ts  # type: ignore[import-not-found]
        from sunpy.util.metadata import MetaDict  # type: ignore[import-not-found]
        from sunkit_instruments import goes_xrs  # type: ignore[import-not-found]
    except Exception as exc:
        return None, {
            "available": False,
            "reason": f"Missing optional dependency: {type(exc).__name__}: {exc}",
            "valid_pair_count": len(valid_pairs),
            "peak_flux_long_w_m2": peak_long,
            "flare_threshold_w_m2": float(min_long_flux_w_m2),
            "model": model_name,
        }

    try:
        index = pd.DatetimeIndex([p[0].replace(tzinfo=None) for p in flare_pairs])
        df = pd.DataFrame(
            {"xrsa": [p[1] for p in flare_pairs], "xrsb": [p[2] for p in flare_pairs]},
            index=index,
        )
        units = {"xrsa": u.W / u.m**2, "xrsb": u.W / u.m**2}
        meta = MetaDict({"telescop": "GOES", "instrume": "XRS"})
        goes_ts = ts.TimeSeries(df, meta, units, source="XRS")
        tem_ts = goes_xrs.calculate_temperature_em(goes_ts, abundance=abundance)
        tem_df = tem_ts.to_dataframe()
    except Exception as exc:
        return None, {
            "available": False,
            "reason": f"{type(exc).__name__}: {exc}",
            "valid_pair_count": len(valid_pairs),
            "peak_flux_long_w_m2": peak_long,
            "flare_threshold_w_m2": float(min_long_flux_w_m2),
            "model": model_name,
        }

    rows: List[Dict[str, Any]] = []
    plot_ts: List[datetime] = []
    plot_xrsa: List[float] = []
    plot_xrsb: List[float] = []
    plot_t: List[float] = []
    plot_em: List[float] = []
    for idx, pair in enumerate(flare_pairs):
        if idx >= len(tem_df):
            break
        row = tem_df.iloc[idx]
        t_val = _to_float(row.get("temperature"))
        em_val = _to_float(row.get("emission_measure"))
        rows.append({
            "timestamp": pair[0],
            "temperature": t_val,
            "emission_measure": em_val,
            "xrsa": pair[1],
            "xrsb": pair[2],
        })
        if t_val is not None and em_val is not None and t_val > 0.0 and em_val > 0.0:
            plot_ts.append(pair[0])
            plot_xrsa.append(pair[1])
            plot_xrsb.append(pair[2])
            plot_t.append(t_val)
            plot_em.append(em_val)

    summary = summarize_goes_temp_em_rows(rows, abundance=abundance, threshold_w_m2=min_long_flux_w_m2)
    summary["valid_pair_count"] = len(valid_pairs)
    summary["peak_flux_long_w_m2"] = peak_long

    plate: Optional[Dict[str, Any]] = None
    if summary.get("available") and output_dir is not None and len(plot_ts) >= 2:
        dest_png = Path(output_dir) / "goes_xrs_temp_em.png"
        try:
            _render_goes_temp_em_plate(
                plot_ts,
                plot_xrsa,
                plot_xrsb,
                plot_t,
                plot_em,
                dest_png,
                abundance=abundance,
            )
            obs_iso = plot_ts[-1].isoformat()
            plate = {
                "key": "goes_xrs_temp_em",
                "title": "GOES-XRS Flare Temperature & Emission Measure",
                "caption": (
                    f"White et al. (2005) isothermal plasma diagnostics ({abundance} abundances); "
                    f"peak T={summary['peak_temperature_mk']:.2f} MK."
                ),
                "category": "goes",
                "source": "NOAA GOES-XRS / sunkit-instruments (White 2005)",
                "method": "sunkit_goes_xrs_tem",
                "observation_time_utc": obs_iso,
                "filename": "goes_xrs_temp_em.png",
                "staged_path": str(dest_png),
            }
        except Exception as exc:
            summary["plate_error"] = f"{type(exc).__name__}: {exc}"

    return plate, summary
