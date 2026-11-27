"""Asyncio cycle scheduler running core monitoring independently of slower science context."""

from __future__ import annotations

import asyncio
import logging
from typing import Awaitable, Callable, Optional

logger = logging.getLogger(__name__)


class CycleScheduler:
    """Runs core monitoring and science-context jobs on independent intervals."""

    def __init__(
        self,
        core_fn: Callable[[], None],
        science_fn: Optional[Callable[[], None]] = None,
        *,
        core_interval_seconds: float = 300.0,
        science_interval_seconds: float = 1800.0,
    ) -> None:
        self.core_fn = core_fn
        self.science_fn = science_fn
        self.core_interval = max(1.0, float(core_interval_seconds))
        self.science_interval = max(1.0, float(science_interval_seconds))
        self._stop = asyncio.Event()

    def stop(self) -> None:
        self._stop.set()

    async def run_loop(self, max_cycles: Optional[int] = None) -> None:
        cycles = 0
        last_science = -self.science_interval
        loop = asyncio.get_running_loop()
        while not self._stop.is_set():
            await asyncio.to_thread(self.core_fn)
            now_mono = loop.time()
            if self.science_fn is not None and (now_mono - last_science) >= self.science_interval:
                try:
                    await asyncio.to_thread(self.science_fn)
                except Exception as exc:
                    logger.warning("Science context cycle error (isolated): %s", exc)
                last_science = now_mono
            cycles += 1
            if max_cycles is not None and cycles >= max_cycles:
                break
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=self.core_interval)
            except asyncio.TimeoutError:
                continue
