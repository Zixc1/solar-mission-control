"""Explicit per-endpoint DONKI health classification (no fragile error-string prefix parsing)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List

from solar_mission_control.domain.enums import ProductStatus
from solar_mission_control.providers.donki.endpoints import DONKI_CORE_ENDPOINTS
from solar_mission_control.providers.product_result import ProductResult


@dataclass(frozen=True)
class DonkiHealthSummary:
    status: str  # AVAILABLE | DEGRADED | UNAVAILABLE
    all_core_failed: bool
    endpoint_status: Dict[str, str] = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)


def classify_donki_health(results: Dict[str, ProductResult]) -> DonkiHealthSummary:
    """Classify overall DONKI status explicitly from per-endpoint ProductResult statuses.

    Ensures HTTP 429 on FLR followed by SKIPPED CME/GST yields ``all_core_failed=True``
    and ``status='UNAVAILABLE'`` rather than misclassifying as DEGRADED.
    """
    ep_status: Dict[str, str] = {}
    errors: List[str] = []

    for endpoint, res in results.items():
        if res.product_status in {ProductStatus.VALID, ProductStatus.EMPTY}:
            ep_status[endpoint] = "AVAILABLE"
        elif res.product_status == ProductStatus.DEGRADED:
            ep_status[endpoint] = "DEGRADED"
        elif res.product_status == ProductStatus.SKIPPED:
            ep_status[endpoint] = "SKIPPED"
            errors.append(f"{endpoint}: {res.error or 'skipped during DONKI HTTP 429 cooldown'}")
        else:
            ep_status[endpoint] = "UNAVAILABLE"
            errors.append(f"{endpoint}: {res.error or res.product_status.value}")

    core_states = [ep_status.get(ep, "UNAVAILABLE") for ep in DONKI_CORE_ENDPOINTS]
    core_ok = sum(1 for st in core_states if st == "AVAILABLE")
    all_core_failed = core_ok == 0

    if all_core_failed:
        overall = "UNAVAILABLE"
    elif any(st != "AVAILABLE" for st in ep_status.values()):
        overall = "DEGRADED"
    else:
        overall = "AVAILABLE"

    return DonkiHealthSummary(
        status=overall,
        all_core_failed=all_core_failed,
        endpoint_status=ep_status,
        errors=errors,
    )
