from __future__ import annotations

from copy import deepcopy

from raster_upscale import __version__
from raster_upscale.jobs.schema import JobFingerprint, fingerprint_sha256
from raster_upscale.planning.preflight import PreflightPlan


def build_job_fingerprint(plan: PreflightPlan) -> JobFingerprint:
    """Bind an executable preflight plan to the contracts that interpret it."""
    identity = _portable_identity(deepcopy(plan.intent))
    protocol_versions = dict(identity.pop("protocol_versions", {}))
    material = {
        "application_version": __version__,
        "command": plan.command,
        "plan_schema_version": plan.schema_version,
        "plan_hash": plan.plan_hash,
        "identity": identity,
        "protocol_versions": protocol_versions,
    }
    return JobFingerprint(value=fingerprint_sha256(material), **material)


def _portable_identity(value):
    """Remove local locators while retaining hashes and execution semantics."""
    if isinstance(value, dict):
        omitted = {"path", "output_root", "job_root", "model_path", "session_map"}
        return {
            key: _portable_identity(item)
            for key, item in value.items()
            if key not in omitted
        }
    if isinstance(value, list):
        return [_portable_identity(item) for item in value]
    return value
