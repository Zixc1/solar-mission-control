"""Solar-MACH multi-spacecraft Parker-spiral magnetic connectivity screening (context-only).

Implements Parker heliospheric magnetic field (HMF) back-mapping and solar-source
connectivity screening across Earth, STEREO-A, Solar Orbiter, Parker Solar Probe, and
BepiColombo following:
  Gieseler, J., Dresing, N., Palmroos, C., von Forstner, J. L. F., Price, D. J.,
  Vainio, R., et al. (2023). Solar-MACH: An open-source tool to analyze solar
  magnetic connection configurations. Frontiers in Astronomy and Space Sciences,
  9:1058810. https://doi.org/10.3389/fspas.2022.1058810
  Web: https://solar-mach.github.io/ | Repo: https://github.com/jgieseler/solarmach (BSD-3-Clause)
  Ecosystem: PyHC (Python in Heliophysics Community) — https://heliopython.org/pyhc-docs/

Strictly context-only: never alters operational risk weights.
"""

from __future__ import annotations

from datetime import datetime, timezone
import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

from solar_mission_control.core.clock import ensure_utc, utcnow
from solar_mission_control.processing.finite_numbers import is_finite_number

AU_KM = 149_597_870.7
RSUN_KM = 695_700.0
SOURCE_SURFACE_RSUN = 2.5
OMEGA_CARRINGTON_RAD_S = (2.0 * math.pi) / (25.38 * 86400.0)

SOLAR_MACH_CREDITS: Dict[str, str] = {
    "name": "Solar-MACH (Solar Magnetic Connection House)",
    "authors": "Jan Gieseler, Nina Dresing, Christian Palmroos, Johan L. Freiherr von Forstner, Daniel J. Price, Rami Vainio et al. (2023)",
    "paper": "Solar-MACH: An open-source tool to analyze solar magnetic connection configurations, Frontiers in Astronomy and Space Sciences 9:1058810",
    "doi": "10.3389/fspas.2022.1058810",
    "paper_url": "https://doi.org/10.3389/fspas.2022.1058810",
    "website": "https://solar-mach.github.io/",
    "repository": "https://github.com/jgieseler/solarmach",
    "license": "BSD-3-Clause",
    "ecosystem": "PyHC (Python in Heliophysics Community) — https://heliopython.org/pyhc-docs/",
}


def _wrap_deg(angle_deg: float) -> float:
    """Wrap angle in degrees into (-180.0, 180.0]."""
    wrapped = ((angle_deg + 180.0) % 360.0) - 180.0
    return 180.0 if wrapped == -180.0 else wrapped


def parker_spiral_footpoint_deg(
    sc_lon_hee_deg: float,
    r_au: float,
    v_sw_kms: float,
) -> float:
    """Compute Parker-spiral magnetic footpoint longitude (HEE/Stonyhurst deg; + = West, - = East)."""
    v_eff = max(200.0, float(v_sw_kms))
    r_km = max(SOURCE_SURFACE_RSUN * RSUN_KM, float(r_au) * AU_KM)
    dr_km = max(0.0, r_km - SOURCE_SURFACE_RSUN * RSUN_KM)
    spiral_rad = (OMEGA_CARRINGTON_RAD_S * dr_km) / v_eff
    return _wrap_deg(float(sc_lon_hee_deg) + math.degrees(spiral_rad))


def _earth_ecliptic_lon_deg(now: datetime) -> float:
    perihelion_earth = datetime(2024, 1, 3, 0, 0, tzinfo=timezone.utc)
    days = (now - perihelion_earth).total_seconds() / 86400.0
    return (102.9 + (days / 365.25636) * 360.0) % 360.0


def _kepler_helio_pos(
    now: datetime,
    *,
    a_au: float,
    e: float,
    period_days: float,
    perihelion_epoch: datetime,
    perihelion_lon_ecl_deg: float,
) -> Tuple[float, float]:
    """Return (r_au, lon_hee_deg) using a lightweight Keplerian screening ephemeris."""
    mean_anom = (2.0 * math.pi * ((now - perihelion_epoch).total_seconds() / (period_days * 86400.0))) % (2.0 * math.pi)
    ecc_anom = mean_anom
    for _ in range(6):
        f_val = ecc_anom - e * math.sin(ecc_anom) - mean_anom
        f_prime = max(1.0e-6, 1.0 - e * math.cos(ecc_anom))
        ecc_anom -= f_val / f_prime
    r_au = a_au * (1.0 - e * math.cos(ecc_anom))
    true_anom = 2.0 * math.atan2(
        math.sqrt(1.0 + e) * math.sin(ecc_anom * 0.5),
        math.sqrt(max(1.0e-9, 1.0 - e)) * math.cos(ecc_anom * 0.5),
    )
    lon_ecl_deg = perihelion_lon_ecl_deg + math.degrees(true_anom)
    lon_hee_deg = _wrap_deg(lon_ecl_deg - _earth_ecliptic_lon_deg(now))
    return r_au, lon_hee_deg


def _pick_reference_source(
    active_regions_disc: Optional[Sequence[Dict[str, Any]]],
    cme_arrivals: Optional[Sequence[Dict[str, Any]]],
) -> Tuple[Optional[float], Optional[str]]:
    if active_regions_disc:
        for ar in active_regions_disc:
            if not isinstance(ar, dict):
                continue
            lon = ar.get("lon_deg")
            if is_finite_number(lon):
                reg = ar.get("region") or "AR"
                loc = ar.get("location") or ""
                lbl = f"AR {reg} ({loc})".strip() if loc else f"AR {reg}"
                return float(lon), lbl
    if cme_arrivals:
        for cme in cme_arrivals:
            if not isinstance(cme, dict):
                continue
            lon = cme.get("longitude_deg")
            if is_finite_number(lon):
                cid = str(cme.get("activity_id") or "CME")
                return float(lon), cid
    return None, None


def compute_solar_mach_connectivity(
    solar_wind_speed_kms: Optional[float],
    *,
    reference_time: Optional[datetime] = None,
    active_regions_disc: Optional[Sequence[Dict[str, Any]]] = None,
    cme_arrivals: Optional[Sequence[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Compute multi-spacecraft Parker-spiral footpoints and SEP magnetic connectivity."""
    now = ensure_utc(reference_time) if reference_time is not None else utcnow()
    if is_finite_number(solar_wind_speed_kms) and 180.0 <= float(solar_wind_speed_kms) <= 2000.0:
        v_sw = float(solar_wind_speed_kms)
        v_sw_source = "observed_l1"
    else:
        v_sw = 400.0
        v_sw_source = "nominal_400"

    from solar_mission_control.providers.stereo.geometry import estimate_stereo_a_separation_deg

    stereo_lon = float(estimate_stereo_a_separation_deg(now))
    solo_r, solo_lon = _kepler_helio_pos(
        now,
        a_au=0.625,
        e=0.54,
        period_days=180.5,
        perihelion_epoch=datetime(2024, 4, 4, 0, 0, tzinfo=timezone.utc),
        perihelion_lon_ecl_deg=140.0,
    )
    psp_r, psp_lon = _kepler_helio_pos(
        now,
        a_au=0.388,
        e=0.882,
        period_days=88.0,
        perihelion_epoch=datetime(2024, 12, 24, 11, 53, tzinfo=timezone.utc),
        perihelion_lon_ecl_deg=93.0,
    )
    bepi_r, bepi_lon = _kepler_helio_pos(
        now,
        a_au=0.387,
        e=0.206,
        period_days=87.97,
        perihelion_epoch=datetime(2025, 1, 9, 0, 0, tzinfo=timezone.utc),
        perihelion_lon_ecl_deg=77.5,
    )

    ref_lon_deg, ref_label = _pick_reference_source(active_regions_disc, cme_arrivals)

    raw_bodies = (
        ("Earth", "Earth", 1.0, 0.0, "#38bdf8"),
        ("STEREO-A", "STEREO-A", 0.96, stereo_lon, "#c084fc"),
        ("SolO", "Solar Orbiter", solo_r, solo_lon, "#34d399"),
        ("PSP", "Parker Solar Probe", psp_r, psp_lon, "#fb923c"),
        ("BepiColombo", "BepiColombo", bepi_r, bepi_lon, "#f472b6"),
    )

    spacecraft: List[Dict[str, Any]] = []
    for short_name, full_name, r_au, lon_hee, color in raw_bodies:
        foot_lon = parker_spiral_footpoint_deg(lon_hee, r_au, v_sw)
        parker_ang = math.degrees(
            math.atan((OMEGA_CARRINGTON_RAD_S * max(0.0, r_au * AU_KM - SOURCE_SURFACE_RSUN * RSUN_KM)) / max(200.0, v_sw))
        )
        dphi = round(_wrap_deg(foot_lon - ref_lon_deg), 1) if ref_lon_deg is not None else None
        spacecraft.append(
            {
                "id": short_name,
                "name": full_name,
                "r_au": round(r_au, 3),
                "lon_hee_deg": round(lon_hee, 1),
                "footpoint_lon_deg": round(foot_lon, 1),
                "parker_angle_deg": round(parker_ang, 1),
                "delta_phi_deg": dphi,
                "color": color,
            }
        )

    earth_entry = spacecraft[0]
    earth_dphi = earth_entry["delta_phi_deg"]
    if ref_lon_deg is None or earth_dphi is None:
        earth_conn = "NO_ACTIVE_SOURCE"
    elif abs(float(earth_dphi)) <= 15.0:
        earth_conn = "WELL_CONNECTED"
    elif abs(float(earth_dphi)) <= 35.0:
        earth_conn = "MODERATELY_CONNECTED"
    else:
        earth_conn = "WEAKLY_CONNECTED"

    solarmach_pkg_installed = False
    try:
        import solarmach  # noqa: F401  # type: ignore[import-not-found]
        solarmach_pkg_installed = True
    except Exception:
        pass

    return {
        "available": True,
        "context_only": True,
        "excluded_from_risk": True,
        "ephemeris_mode": "keplerian_screening",
        "solar_wind_speed_kms": round(v_sw, 1),
        "v_sw_source": v_sw_source,
        "reference_source_label": ref_label,
        "reference_lon_deg": round(ref_lon_deg, 1) if ref_lon_deg is not None else None,
        "earth_footpoint_lon_deg": earth_entry["footpoint_lon_deg"],
        "earth_delta_phi_deg": earth_dphi,
        "earth_sep_connectivity": earth_conn,
        "spacecraft": spacecraft,
        "solarmach_package_installed": solarmach_pkg_installed,
        "credits": dict(SOLAR_MACH_CREDITS),
    }
