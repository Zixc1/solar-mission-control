"""Parker Solar Probe WISPR science-context adapter (strictly gated by enable_wispr)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class WISPRStatus:
    enabled: bool
    available: bool
    reason: str
    latest_path: Optional[str] = None


def check_wispr_context(enable_wispr: bool = True, local_fits_path: Optional[str] = None) -> WISPRStatus:
    """Respect ``enable_wispr=False`` explicitly; never pull remote WISPR unless enabled."""
    if not enable_wispr:
        return WISPRStatus(enabled=False, available=False, reason="disabled_by_config")
    if local_fits_path:
        return WISPRStatus(enabled=True, available=True, reason="local_archive", latest_path=local_fits_path)
    return WISPRStatus(enabled=True, available=False, reason="no_local_wispr_product_configured")
