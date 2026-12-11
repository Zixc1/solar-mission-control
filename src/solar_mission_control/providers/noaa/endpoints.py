"""NOAA SWPC public JSON product endpoints."""

from __future__ import annotations

NOAA_BASE = "https://services.swpc.noaa.gov"

NOAA_ENDPOINTS = {
    "goes_xray": f"{NOAA_BASE}/json/goes/primary/xrays-1-day.json",
    "goes_xray_secondary": f"{NOAA_BASE}/json/goes/secondary/xrays-1-day.json",
    "goes_protons": f"{NOAA_BASE}/json/goes/primary/integral-protons-1-day.json",
    "goes_protons_secondary": f"{NOAA_BASE}/json/goes/secondary/integral-protons-1-day.json",
    "goes_electrons": f"{NOAA_BASE}/json/goes/primary/integral-electrons-1-day.json",
    "goes_electrons_secondary": f"{NOAA_BASE}/json/goes/secondary/integral-electrons-1-day.json",
    "rtsw_plasma": f"{NOAA_BASE}/json/rtsw/rtsw_wind_1m.json",
    "rtsw_mag": f"{NOAA_BASE}/json/rtsw/rtsw_mag_1m.json",
    "kp_observations": f"{NOAA_BASE}/products/noaa-planetary-k-index.json",
    "kp_forecasts": f"{NOAA_BASE}/products/noaa-planetary-k-index-forecast.json",
    "dst": f"{NOAA_BASE}/products/kyoto-dst.json",
    "probabilities": f"{NOAA_BASE}/json/solar_probabilities.json",
    "active_regions": f"{NOAA_BASE}/json/solar_regions.json",
    "f107": f"{NOAA_BASE}/json/f107_cm_flux.json",
    "f107_cycle": f"{NOAA_BASE}/json/solar-cycle/f10-7cm-flux.json",
    "alerts": f"{NOAA_BASE}/products/alerts.json",
}
