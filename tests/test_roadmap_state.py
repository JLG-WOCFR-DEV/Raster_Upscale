from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def test_generated_roadmap_state_is_current() -> None:
    repository = Path(__file__).parents[1]
    subprocess.run(
        [sys.executable, "scripts/generate_roadmap_state.py", "--check"],
        cwd=repository,
        check=True,
    )
