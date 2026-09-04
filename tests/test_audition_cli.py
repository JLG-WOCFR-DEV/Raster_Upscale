from __future__ import annotations

import json
from pathlib import Path

from PIL import Image
from typer.testing import CliRunner

from raster_upscale.cli import app
from raster_upscale.contracts.machine import MachineResultEnvelope


def _candidate(identifier: str, label: str, sharpening: float) -> str:
    return json.dumps(
        {
            "candidate_id": identifier,
            "label": label,
            "model_id": "lanczos",
            "intent": "faithful",
            "domain": "photo",
            "device": "cpu",
            "dtype": "uint8",
            "seed": 42,
            "parameters": {"reducing_gap": 3.0, "sharpening": sharpening},
            "model_path": None,
        }
    )


def test_audition_cli_emits_a_machine_result_for_two_local_candidates(tmp_path: Path) -> None:
    source = tmp_path / "source.png"
    Image.new("RGB", (80, 72), (31, 47, 63)).save(source)

    result = CliRunner().invoke(
        app,
        [
            "audition",
            "run",
            str(source),
            "--cache-root",
            str(tmp_path / "cache"),
            "--scale",
            "2",
            "--roi",
            "8,8,40,32",
            "--candidate",
            _candidate("candidate-1", "Fidèle", 0.0),
            "--candidate",
            _candidate("candidate-2", "Net", 0.65),
            "--json",
            "--progress",
            "off",
        ],
    )

    assert result.exit_code == 0, result.output
    envelope = MachineResultEnvelope.model_validate_json(result.stdout)
    assert envelope.command == "audition.run"
    assert envelope.status.value == "succeeded"
    assert envelope.result is not None
    assert envelope.result["status"] == "succeeded"
    assert [item["cache_hit"] for item in envelope.result["candidates"]] == [False, False]


def test_audition_cli_rejects_an_ambiguous_roi_before_creating_cache(tmp_path: Path) -> None:
    source = tmp_path / "source.png"
    Image.new("RGB", (80, 72), (31, 47, 63)).save(source)
    cache = tmp_path / "cache"

    result = CliRunner().invoke(
        app,
        [
            "audition",
            "run",
            str(source),
            "--cache-root",
            str(cache),
            "--scale",
            "2",
            "--roi",
            "8,8,40",
            "--candidate",
            _candidate("candidate-1", "A", 0.0),
            "--candidate",
            _candidate("candidate-2", "B", 0.65),
            "--json",
        ],
    )

    assert result.exit_code == 2
    envelope = MachineResultEnvelope.model_validate_json(result.stdout)
    assert envelope.error is not None
    assert envelope.error.code == "audition.configuration"
    assert not cache.exists()
