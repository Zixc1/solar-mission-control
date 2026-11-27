"""ContextVar-isolated capture and batch scopes safe across concurrent async coroutines."""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from typing import Iterator, Optional

from solar_mission_control.transport.fetch_result import AcquisitionBatch, FetchCapture, FetchResult

_CAPTURE_VAR: ContextVar[Optional[FetchCapture]] = ContextVar("smc_fetch_capture", default=None)
_BATCH_VAR: ContextVar[Optional[AcquisitionBatch]] = ContextVar("smc_acquisition_batch", default=None)


def current_capture() -> Optional[FetchCapture]:
    return _CAPTURE_VAR.get()


def current_batch() -> Optional[AcquisitionBatch]:
    return _BATCH_VAR.get()


def record_fetch_result(result: FetchResult) -> None:
    capture = _CAPTURE_VAR.get()
    if capture is not None:
        capture.record(result)


@contextmanager
def capture_fetch_results(capture: Optional[FetchCapture] = None) -> Iterator[FetchCapture]:
    cap = capture if capture is not None else FetchCapture()
    token = _CAPTURE_VAR.set(cap)
    try:
        yield cap
    finally:
        _CAPTURE_VAR.reset(token)


@contextmanager
def use_acquisition_batch(batch: AcquisitionBatch) -> Iterator[AcquisitionBatch]:
    token = _BATCH_VAR.set(batch)
    try:
        yield batch
    finally:
        _BATCH_VAR.reset(token)
