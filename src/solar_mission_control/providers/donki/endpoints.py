"""NASA DONKI API endpoint definitions."""

from __future__ import annotations

DONKI_BASE = "https://api.nasa.gov/DONKI"
DONKI_CCMC_BASE = "https://ccmc.gsfc.nasa.gov/DONKI-API/get"

DONKI_ENDPOINTS = {
    "FLR": f"{DONKI_BASE}/FLR",
    "CME": f"{DONKI_BASE}/CME",
    "CMEAnalysis": f"{DONKI_BASE}/CMEAnalysis",
    "GST": f"{DONKI_BASE}/GST",
    "IPS": f"{DONKI_BASE}/IPS",
    "SEP": f"{DONKI_BASE}/SEP",
    "HSS": f"{DONKI_BASE}/HSS",
    "WSAEnlilSimulations": f"{DONKI_BASE}/WSAEnlilSimulations",
    "notifications": f"{DONKI_BASE}/notifications",
    "MPC": f"{DONKI_BASE}/MPC",
    "RBE": f"{DONKI_BASE}/RBE",
}

DONKI_CCMC_ENDPOINTS = {k: f"{DONKI_CCMC_BASE}/{k}" for k in DONKI_ENDPOINTS}

DONKI_CORE_ENDPOINTS = ("FLR", "CME", "GST")
