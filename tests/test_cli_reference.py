from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from scripts.generate_cli_reference import render_cli_reference


def test_generated_cli_reference_is_current() -> None:
    repository = Path(__file__).parents[1]
    subprocess.run(
        [sys.executable, "scripts/generate_cli_reference.py", "--check"],
        cwd=repository,
        check=True,
    )


def test_generated_cli_reference_has_portable_path_defaults() -> None:
    repository = Path(__file__).parents[1]
    reference = render_cli_reference()

    assert str(repository) not in reference
    assert "src/raster_upscale/corpus/builtin/degradation-distribution-v1.yaml" in reference
    assert "benchmarks/external-imports" in reference
