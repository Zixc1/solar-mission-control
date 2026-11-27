"""OS-level subprocess worker isolating PySPEDAS/CDF loads with a hard kill deadline."""

from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import dataclass
from typing import Any, Dict, Optional


@dataclass(frozen=True)
class WorkerResult:
    ok: bool
    timed_out: bool
    payload: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    returncode: Optional[int] = None


def run_isolated_worker(
    module_func: str,
    kwargs: Dict[str, Any],
    timeout_seconds: float = 45.0,
    extra_pythonpath: Optional[str] = None,
) -> WorkerResult:
    """Execute ``module:function`` in a child Python process killed by the OS on timeout."""
    if ":" not in module_func:
        return WorkerResult(ok=False, timed_out=False, error="module_func must be 'module:func'")
    mod_name, func_name = module_func.split(":", 1)
    runner = (
        "import importlib, json, sys; "
        "args = json.loads(sys.argv[1]); "
        f"mod = importlib.import_module({mod_name!r}); "
        f"fn = getattr(mod, {func_name!r}); "
        "res = fn(**args); "
        "print(json.dumps(res, default=str))"
    )
    env = None
    if extra_pythonpath:
        import os
        env = dict(os.environ)
        prev = env.get("PYTHONPATH", "")
        env["PYTHONPATH"] = f"{extra_pythonpath}{os.pathsep}{prev}" if prev else extra_pythonpath

    try:
        proc = subprocess.run(
            [sys.executable, "-c", runner, json.dumps(kwargs)],
            capture_output=True,
            text=True,
            timeout=max(0.1, float(timeout_seconds)),
            env=env,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return WorkerResult(
            ok=False,
            timed_out=True,
            error=f"PSP subprocess worker exceeded hard deadline ({timeout_seconds}s) and was killed",
        )
    except Exception as exc:
        return WorkerResult(ok=False, timed_out=False, error=f"{type(exc).__name__}: {exc}")

    if proc.returncode != 0:
        return WorkerResult(
            ok=False,
            timed_out=False,
            returncode=proc.returncode,
            error=(proc.stderr or proc.stdout or f"exit code {proc.returncode}").strip()[:500],
        )

    out_lines = [line for line in proc.stdout.splitlines() if line.strip()]
    if not out_lines:
        return WorkerResult(ok=False, timed_out=False, returncode=0, error="Worker produced empty output")
    try:
        payload = json.loads(out_lines[-1])
    except json.JSONDecodeError as exc:
        return WorkerResult(ok=False, timed_out=False, returncode=0, error=f"Malformed worker JSON: {exc}")
    return WorkerResult(ok=True, timed_out=False, payload=payload, returncode=0)
