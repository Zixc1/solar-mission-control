"""Failure isolation wrapper keeping optional steps from crashing core monitoring."""

from __future__ import annotations

import logging
from typing import Callable, List, TypeVar

T = TypeVar("T")
logger = logging.getLogger(__name__)


def isolated_step(name: str, fn: Callable[[], T], errors: List[str], default: T) -> T:
    try:
        return fn()
    except Exception as exc:
        msg = f"{name}: {type(exc).__name__}: {exc}"
        logger.warning("Isolated step failure: %s", msg)
        errors.append(msg)
        return default
