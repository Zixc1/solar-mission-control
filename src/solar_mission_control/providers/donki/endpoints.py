"""NASA DONKI API endpoint definitions."""

from __future__ import annotations

DONKI_BASE = "https://api.nasa.gov/DONKI"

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
}

DONKI_CORE_ENDPOINTS = ("FLR", "CME", "GST")
