"""Generate, check, and structurally validate JSON Schemas for Solar Mission Control 6.0."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List

SCHEMA_DEFS: Dict[str, Dict[str, Any]] = {
    "config.schema.json": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "SolarMissionControlConfig",
        "type": "object",
        "required": ["general", "acquisition", "l1_policy", "risk", "nowcasting", "publication", "alerting", "service"],
        "properties": {
            "general": {"type": "object", "required": ["profile", "runtime_dir"]},
            "risk": {"type": "object", "required": ["required_components", "context_only_components"]},
            "service": {"type": "object", "required": ["host", "port"]},
        },
    },
    "snapshot.schema.json": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "ReportSnapshot",
        "type": "object",
        "required": ["schema_version", "run_id", "generated_at", "content_hash", "conditions", "data_quality", "risk", "forecast_outlook", "nowcast"],
        "properties": {
            "schema_version": {"type": "string"},
            "run_id": {"type": "string"},
            "generated_at": {"type": "string"},
            "content_hash": {"type": "string"},
            "conditions": {"type": "object"},
            "data_quality": {"type": "object"},
            "risk": {"type": "object"},
        },
    },
    "observation.schema.json": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "ObservationMeasurement",
        "type": "object",
        "required": ["name", "value", "units", "source", "product", "observation_time", "retrieved_at", "provider_issued_at", "quality_status", "quality_flags"],
        "properties": {
            "name": {"type": "string"},
            "value": {"type": ["number", "null"]},
            "units": {"type": "string"},
            "source": {"type": "string"},
            "product": {"type": "string"},
            "quality_flags": {"type": "array"},
        },
    },
    "forecast.schema.json": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "ForecastIssuance",
        "type": "object",
        "required": ["forecast_id", "available", "model_id", "model_version", "configuration_hash", "input_snapshot_id", "issued_at", "target_start", "target_end", "target_semantics"],
        "properties": {
            "forecast_id": {"type": "string"},
            "available": {"type": "boolean"},
            "model_version": {"type": "string"},
            "target_semantics": {"type": "string"},
        },
    },
    "incident.schema.json": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "AlertIncident",
        "type": "object",
        "required": ["incident_id", "fingerprint", "kind", "title", "status", "data_quality_severity", "opened_at", "updated_at", "assessment_status"],
        "properties": {
            "incident_id": {"type": "string"},
            "status": {"type": "string", "enum": ["OPEN", "UPDATED", "ACKNOWLEDGED", "RESOLVED", "EXPIRED"]},
            "scientific_severity": {"type": ["string", "null"]},
        },
    },
    "stream_event.schema.json": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "StreamEvent",
        "type": "object",
        "required": ["event_id", "event_type", "timestamp", "data"],
        "properties": {
            "event_id": {"type": "string"},
            "event_type": {"type": "string"},
            "timestamp": {"type": "string"},
            "data": {"type": "object"},
        },
    },
    "replay_manifest.schema.json": {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "ReplayResult",
        "type": "object",
        "required": ["policy", "retrospective_analysis", "simulated_at", "configuration_hash", "assessment_hash", "assessment", "execution"],
        "properties": {
            "policy": {"type": "string", "enum": ["as_known_then", "final_revised_truth"]},
            "retrospective_analysis": {"type": "boolean"},
            "assessment_hash": {"type": "string"},
            "execution": {"type": "object"},
        },
    },
}

_PY_TYPES = {
    "object": dict,
    "array": list,
    "string": str,
    "boolean": bool,
    "number": (int, float),
    "integer": int,
    "null": type(None),
}


def validate_against_schema(instance: Any, schema: Dict[str, Any]) -> List[str]:
    """Structural validator working natively offline without external jsonschema dependency."""
    try:
        import jsonschema  # type: ignore[import-not-found]
        jsonschema.validate(instance=instance, schema=schema)
        return []
    except ImportError:
        pass
    except Exception as exc:
        return [str(exc)]

    errors: List[str] = []
    expected = schema.get("type")
    if expected:
        allowed = expected if isinstance(expected, list) else [expected]
        ok = False
        for t in allowed:
            if t == "number" and isinstance(instance, bool):
                continue
            py_t = _PY_TYPES.get(t)
            if py_t and isinstance(instance, py_t):
                ok = True
                break
        if not ok:
            errors.append(f"Expected type {expected}, got {type(instance).__name__}")
            return errors

    if isinstance(instance, dict):
        for req in schema.get("required", []):
            if req not in instance:
                errors.append(f"Missing required field: {req}")
        for k, subschema in (schema.get("properties") or {}).items():
            if k in instance:
                errors.extend(validate_against_schema(instance[k], subschema))
    if "enum" in schema and instance not in schema["enum"]:
        errors.append(f"Value {instance!r} not in enum {schema['enum']}")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate or verify 6.0 JSON Schemas")
    parser.add_argument("--check", action="store_true", help="Check existing schemas match generator")
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent.parent
    schemas_dir = repo_root / "schemas"
    schemas_dir.mkdir(parents=True, exist_ok=True)

    for fname, schema in SCHEMA_DEFS.items():
        path = schemas_dir / fname
        rendered = json.dumps(schema, indent=2, sort_keys=True) + "\n"
        if args.check:
            if not path.is_file() or path.read_text(encoding="utf-8") != rendered:
                raise SystemExit(f"Schema drift detected: {path}")
        else:
            path.write_text(rendered, encoding="utf-8")
    print(f"{'Verified' if args.check else 'Generated'} {len(SCHEMA_DEFS)} schemas in {schemas_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
