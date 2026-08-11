from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

from raster_upscale.image.io_benchmark import ImageIoBenchmarkRecord


def test_image_io_benchmark_records_transport_parity_without_selecting_backend(
    tmp_path: Path,
) -> None:
    root = Path(__file__).parents[1]
    report_path = tmp_path / "report.json"

    command = [
        sys.executable,
        str(root / "scripts" / "benchmark_image_io.py"),
        "--fixtures-dir",
        str(tmp_path / "fixtures"),
        "--fixture-edge",
        "16",
        "--minimum-large-image-pixels",
        "256",
        "--repeat",
        "1",
        "--output",
        str(report_path),
    ]
    subprocess.run(
        command,
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    )

    record = ImageIoBenchmarkRecord.model_validate_json(report_path.read_text(encoding="utf-8"))
    assert record.selected_backend is None
    assert all(record.coverage.values())
    assert {probe.backend for probe in record.backends} == {"pillow", "libvips"}
    pillow_cases = [case for case in record.cases if case.backend == "pillow"]
    assert len(pillow_cases) == 3
    assert all(case.status == "succeeded" for case in pillow_cases)
    assert {case.bit_depth for case in pillow_cases} == {8, 16}

    repeated = subprocess.run(
        command,
        cwd=root,
        check=False,
        capture_output=True,
        text=True,
    )
    assert repeated.returncode != 0
    assert "--overwrite-fixtures" in repeated.stderr


def test_image_io_benchmark_refuses_ready_status_for_incomplete_evidence() -> None:
    with pytest.raises(ValidationError, match="decision status disagrees"):
        ImageIoBenchmarkRecord.model_validate(
            {
                "created_at": "2026-08-11T00:00:00Z",
                "repeat_count": 1,
                "minimum_large_image_pixels": 1,
                "environment": {},
                "backends": [],
                "cases": [],
                "coverage": {
                    "large_image": False,
                    "alpha": False,
                    "icc": False,
                    "sixteen_bit": False,
                },
                "decision_status": "ready-for-human-review",
                "selected_backend": None,
                "limitations": ["fixture-only"],
            }
        )
