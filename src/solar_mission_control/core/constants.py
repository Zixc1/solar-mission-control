"""Operational constants and physical/scientific contract definitions."""

from __future__ import annotations

REQUIRED_RISK_COMPONENTS = ("xray", "protons", "solar_wind", "kp")
CONTEXT_ONLY_COMPONENTS = ("dst",)

DEFAULT_RISK_WEIGHTS = {
    "xray": 0.25,
    "protons": 0.20,
    "geomagnetic": 0.30,
    "solar_wind": 0.25,
}

DEFAULT_FRESHNESS_LIMITS_SECONDS = {
    "xray": 3600,
    "protons": 3600,
    "solar_wind": 3600,
    "kp": 25200,
    "dst": 14400,
}

L1_SOURCE_PRIORITY = ("SOLAR-1", "IMAP", "DSCOVR", "ACE")

# Physical bounds for plausibility screening
SOLAR_WIND_SPEED_BOUNDS_KMS = (150.0, 3000.0)
SOLAR_WIND_DENSITY_BOUNDS_CC = (0.05, 500.0)
SOLAR_WIND_TEMP_BOUNDS_K = (1e3, 1e8)
IMF_BT_BOUNDS_NT = (0.0, 250.0)
IMF_BZ_BOUNDS_NT = (-200.0, 200.0)
KP_BOUNDS = (0.0, 9.0)
DST_BOUNDS_NT = (-1000.0, 200.0)
XRAY_FLUX_BOUNDS_WM2 = (1e-10, 1e-1)
PROTON_FLUX_BOUNDS_PFU = (1e-4, 1e7)

# NOAA R / S / G scale thresholds
XRAY_CLASS_THRESHOLDS = (
    ("X", 1e-4),
    ("M", 1e-5),
    ("C", 1e-6),
    ("B", 1e-7),
    ("A", 1e-8),
)

PROTON_S_SCALE_THRESHOLDS = (
    ("S5", 1e5),
    ("S4", 1e4),
    ("S3", 1e3),
    ("S2", 1e2),
    ("S1", 10.0),
)

KP_G_SCALE_THRESHOLDS = (
    ("G5", 9.0),
    ("G4", 8.0),
    ("G3", 7.0),
    ("G2", 6.0),
    ("G1", 5.0),
)

RISK_LEVEL_THRESHOLDS = (
    ("SEVERE", 80.0),
    ("HIGH", 60.0),
    ("MODERATE", 40.0),
    ("ELEVATED", 20.0),
    ("NOMINAL", 0.0),
)

ENSEMBLE_SPREAD_INTERPRETATION = "member_disagreement_diagnostic_only"
KP_TARGET_SEMANTICS_3H = "three_hour_interval"
DST_TARGET_SEMANTICS_HOURLY = "hourly_point_estimate"

AU_KM = 149_597_870.7
EARTH_RADIUS_KM = 6_371.0
