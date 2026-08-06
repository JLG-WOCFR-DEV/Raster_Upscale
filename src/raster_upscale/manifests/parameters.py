from __future__ import annotations

from numbers import Real
from typing import Any

from raster_upscale.manifests.schema import ModelManifest, ParameterSpec


def resolve_parameters(manifest: ModelManifest, overrides: dict[str, Any]) -> dict[str, Any]:
    unknown = sorted(set(overrides) - set(manifest.parameters))
    if unknown:
        raise ValueError(
            f"Unknown parameter(s) for '{manifest.id}': {', '.join(unknown)}"
        )

    resolved: dict[str, Any] = {}
    for name, spec in manifest.parameters.items():
        value = overrides[name] if name in overrides else spec.default
        resolved[name] = _validate_value(name, value, spec)
    return resolved


def _validate_value(name: str, value: Any, spec: ParameterSpec) -> Any:
    if spec.type == "boolean":
        if not isinstance(value, bool):
            raise ValueError(f"Parameter '{name}' must be a boolean")
    elif spec.type == "integer":
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"Parameter '{name}' must be an integer")
    elif spec.type == "number":
        if isinstance(value, bool) or not isinstance(value, Real):
            raise ValueError(f"Parameter '{name}' must be a number")
        value = float(value)
    elif spec.type == "string":
        if not isinstance(value, str):
            raise ValueError(f"Parameter '{name}' must be a string")
    elif spec.type == "enum":
        if value not in (spec.choices or []):
            allowed = ", ".join(map(str, spec.choices or []))
            raise ValueError(f"Parameter '{name}' must be one of: {allowed}")

    if spec.type in {"integer", "number"}:
        if spec.minimum is not None and value < spec.minimum:
            raise ValueError(f"Parameter '{name}' must be >= {spec.minimum}")
        if spec.maximum is not None and value > spec.maximum:
            raise ValueError(f"Parameter '{name}' must be <= {spec.maximum}")
    return value
