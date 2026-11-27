"""Application lifecycle hooks and graceful shutdown coordination."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Callable, List

logger = logging.getLogger(__name__)


@dataclass
class LifecycleManager:
    """Tracks startup and shutdown hooks for CLI and Service profiles."""

    started: bool = False
    _startup_hooks: List[Callable[[], None]] = field(default_factory=list)
    _shutdown_hooks: List[Callable[[], None]] = field(default_factory=list)

    def on_startup(self, hook: Callable[[], None]) -> None:
        self._startup_hooks.append(hook)

    def on_shutdown(self, hook: Callable[[], None]) -> None:
        self._shutdown_hooks.append(hook)

    def start(self) -> None:
        if self.started:
            return
        for hook in self._startup_hooks:
            hook()
        self.started = True

    def stop(self) -> None:
        if not self.started:
            return
        for hook in reversed(self._shutdown_hooks):
            try:
                hook()
            except Exception as exc:  # pragma: no cover - defensive shutdown
                logger.warning("Shutdown hook failed: %s", exc)
        self.started = False
