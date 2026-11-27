"""Same-directory atomic file writer using os.replace to prevent partial reads."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from solar_mission_control.publication.serialization import json_safe_value


def atomic_write_bytes(path: str | Path, data: bytes) -> Path:
    """Write ``data`` to a temp file in ``path.parent`` then replace atomically."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=str(target.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, target)
    except Exception:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise
    return target


def atomic_write_text(path: str | Path, text: str, encoding: str = "utf-8") -> Path:
    return atomic_write_bytes(path, text.encode(encoding))


def atomic_write_json(path: str | Path, obj: Any, *, indent: int = 2) -> Path:
    payload = json.dumps(json_safe_value(obj), indent=indent, sort_keys=True, allow_nan=False)
    return atomic_write_text(path, payload + "\n")
