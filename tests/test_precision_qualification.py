from __future__ import annotations

import json
from pathlib import Path

from raster_upscale.evaluation.precision import (
    audit_mflux_precision,
    inspect_session_precision,
)


def _write_session(
    root: Path,
    *,
    session_id: str,
    model_id: str = "mflux-seedvr2-3b",
    actual_dtype: str | None = None,
    run_actual_dtypes: list[str | None],
) -> Path:
    root.mkdir(parents=True)
    results = []
    for index, run_dtype in enumerate(run_actual_dtypes):
        relative = Path("runs") / f"run-{index}"
        run_directory = root / relative
        run_directory.mkdir(parents=True)
        (run_directory / "run.json").write_text(
            json.dumps(
                {
                    "request": {"dtype": "fp16", "actual_dtype": run_dtype},
                    "adapter_metrics": {},
                }
            ),
            encoding="utf-8",
        )
        results.append(
            {
                "status": "succeeded",
                "run_directory": relative.as_posix(),
            }
        )
    (root / "session.json").write_text(
        json.dumps(
            {
                "session_id": session_id,
                "model_id": model_id,
                "dtype": "fp16",
                "requested_dtype": "fp16" if actual_dtype else None,
                "actual_dtype": actual_dtype,
                "parameters": {"quantize_bits": 0},
                "results": results,
            }
        ),
        encoding="utf-8",
    )
    return root


def test_precision_audit_quarantines_legacy_mflux_without_mutating_it(tmp_path: Path) -> None:
    legacy = _write_session(
        tmp_path / "benchmarks" / "legacy",
        session_id="legacy",
        run_actual_dtypes=[None, None],
    )
    original = (legacy / "session.json").read_bytes()

    record = inspect_session_precision(legacy)

    assert record["requested_dtype"] == "fp16"
    assert record["actual_dtype"] is None
    assert record["inferred_actual_dtype"] == "bf16"
    assert record["precision_status"] == "precision_unverified"
    assert record["eligible_for_controlled_precision_comparison"] is False
    assert record["runs_missing_actual_dtype"] == 2
    assert (legacy / "session.json").read_bytes() == original


def test_precision_audit_qualifies_consistent_new_sessions_and_writes_report(
    tmp_path: Path,
) -> None:
    benchmark_root = tmp_path / "benchmarks"
    _write_session(
        benchmark_root / "verified",
        session_id="verified",
        actual_dtype="fp16",
        run_actual_dtypes=["fp16", "torch.float16"],
    )
    _write_session(
        benchmark_root / "other-engine",
        session_id="other",
        model_id="lanczos",
        actual_dtype="uint8",
        run_actual_dtypes=["uint8"],
    )
    output = tmp_path / "precision-audit.json"

    report = audit_mflux_precision(benchmark_root, output_path=output)

    assert report["summary"] == {
        "sessions": 1,
        "verified": 1,
        "precision_unverified": 0,
    }
    assert report["sessions"][0]["actual_dtype"] == "fp16"
    assert report["sessions"][0]["precision_status"] == "verified"
    assert json.loads(output.read_text(encoding="utf-8"))["summary"] == report["summary"]
