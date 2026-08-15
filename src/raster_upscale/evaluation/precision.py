from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from raster_upscale.storage import write_json_atomic


def inspect_session_precision(session_directory: Path) -> dict[str, Any]:
    root = session_directory.resolve()
    session_path = root / "session.json"
    session = json.loads(session_path.read_text(encoding="utf-8"))
    requested = session.get("requested_dtype") or session.get("dtype")
    declared_actual = session.get("actual_dtype")
    model_session = session.get("model_session") or {}
    if not declared_actual:
        declared_actual = model_session.get("actual_dtype")

    run_dtypes: set[str] = set()
    missing_run_dtype = 0
    run_count = 0
    for result in session.get("results", []):
        relative = result.get("run_directory")
        if not relative:
            continue
        run_path = root / relative / "run.json"
        if not run_path.is_file():
            continue
        run_count += 1
        run = json.loads(run_path.read_text(encoding="utf-8"))
        request = run.get("request") or {}
        actual = request.get("actual_dtype")
        metrics = run.get("adapter_metrics") or {}
        if not actual:
            actual = metrics.get("actual_dtype")
        if not actual:
            ready = metrics.get("worker_ready_metrics") or {}
            actual = ready.get("actual_dtype") or ready.get("dtype")
        if isinstance(actual, str) and actual:
            run_dtypes.add(_normalise_dtype(actual))
        else:
            missing_run_dtype += 1

    actual = _normalise_dtype(str(declared_actual)) if declared_actual else None
    if actual is None and len(run_dtypes) == 1 and missing_run_dtype == 0:
        actual = next(iter(run_dtypes))
    consistent = not run_dtypes or actual is None or run_dtypes == {actual}
    verified = bool(actual and missing_run_dtype == 0 and consistent)
    model_id = str(session.get("model_id") or "")
    inferred_actual = "bf16" if model_id.startswith("mflux-seedvr2") and not actual else None
    status = "verified" if verified else "precision_unverified"
    return {
        "session_id": session.get("session_id"),
        "session_path": str(root),
        "model_id": model_id,
        "requested_dtype": requested,
        "actual_dtype": actual,
        "inferred_actual_dtype": inferred_actual,
        "precision_status": status,
        "eligible_for_controlled_precision_comparison": verified,
        "quantize_bits": (session.get("parameters") or {}).get("quantize_bits"),
        "run_count": run_count,
        "runs_missing_actual_dtype": missing_run_dtype,
        "observed_run_dtypes": sorted(run_dtypes),
        "raw_evidence_mutated": False,
    }


def audit_mflux_precision(
    benchmark_root: Path,
    *,
    output_path: Path | None = None,
) -> dict[str, Any]:
    benchmark_label = benchmark_root.as_posix()
    root = benchmark_root.resolve()
    sessions: list[dict[str, Any]] = []
    for session_path in sorted(root.rglob("session.json")) if root.is_dir() else []:
        try:
            payload = json.loads(session_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not str(payload.get("model_id") or "").startswith("mflux-seedvr2"):
            continue
        record = inspect_session_precision(session_path.parent)
        record["session_path"] = session_path.parent.relative_to(root).as_posix()
        sessions.append(record)

    verified = sum(item["precision_status"] == "verified" for item in sessions)
    report = {
        "schema_version": 1,
        "generated_at": datetime.now(UTC).isoformat(),
        "benchmark_root": benchmark_label,
        "policy": (
            "Raw sessions remain immutable. A session is eligible for controlled precision "
            "comparison only when every available run records one consistent actual_dtype. "
            "Legacy MFLUX 0.18 sessions without that field are precision_unverified; bf16 is "
            "reported only as an inference from the historical runtime default."
        ),
        "summary": {
            "sessions": len(sessions),
            "verified": verified,
            "precision_unverified": len(sessions) - verified,
        },
        "sessions": sessions,
    }
    if output_path is not None:
        write_json_atomic(output_path, report)
    return report


def _normalise_dtype(value: str) -> str:
    lowered = value.lower()
    if "bfloat16" in lowered or lowered == "bf16":
        return "bf16"
    if "float16" in lowered or lowered == "fp16":
        return "fp16"
    if "float32" in lowered or lowered == "fp32":
        return "fp32"
    return value
