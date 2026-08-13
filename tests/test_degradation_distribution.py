"""Degradation-distribution-v1 spec, ops, and deterministic generator."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest
import yaml
from PIL import Image
from pydantic import ValidationError
from typer.testing import CliRunner

from raster_upscale.campaign.io import load_campaign
from raster_upscale.cli import app
from raster_upscale.corpus.degradations import apply_degradation
from raster_upscale.corpus.distribution import (
    DEFAULT_SPEC_PATH,
    DegradationDistributionSpec,
    generate_degradation_distribution_corpus,
    load_distribution_spec,
)
from raster_upscale.corpus.generate import generate_smoke_corpus
from raster_upscale.corpus.repository import load_corpus, validate_corpus_files
from raster_upscale.corpus.schema import DegradationStep


def _tiny_smoke(tmp_path: Path) -> Path:
    smoke = tmp_path / "smoke"
    generate_smoke_corpus(smoke, cases_per_family=2, include_technical=False, overwrite=True)
    return smoke / "corpus.json"


def test_builtin_spec_loads_and_is_frozen() -> None:
    spec = load_distribution_spec(DEFAULT_SPEC_PATH)
    assert spec.id == "degradation-distribution-v1"
    assert spec.seed == 20260813
    assert spec.created_at == datetime(2026, 8, 13, tzinfo=UTC)
    assert spec.holdout.usage == "final-test-only"
    assert spec.holdout.sources == []
    assert spec.scales == [2, 4]
    assert spec.severities == ["mild", "moderate", "severe"]
    assert len(spec.content_families) == 8
    assert spec.medoids_per_stratum == 1
    expected = 8 * 2 * 3 * 1
    assert expected == 48


def test_new_degradation_ops_are_deterministic() -> None:
    source = Image.new("RGB", (48, 32), (40, 80, 120))
    steps = [
        DegradationStep(
            operation="anisotropic_blur",
            parameters={"radius": 1.2, "ratio": 3.0, "angle_deg": 35.0},
        ),
        DegradationStep(operation="poisson_noise", parameters={"scale": 24.0}),
        DegradationStep(
            operation="double_jpeg",
            parameters={"quality": 55, "second_quality": 40, "subsampling": 2},
        ),
    ]
    first = apply_degradation(source, steps, seed=20260813)
    second = apply_degradation(source, steps, seed=20260813)
    other = apply_degradation(source, steps, seed=7)
    assert np.array_equal(np.asarray(first), np.asarray(second))
    assert not np.array_equal(np.asarray(first), np.asarray(other))


def test_generate_distribution_is_deterministic(tmp_path: Path) -> None:
    source = _tiny_smoke(tmp_path)
    first_dir = tmp_path / "dist-a"
    second_dir = tmp_path / "dist-b"
    first, _ = generate_degradation_distribution_corpus(
        first_dir,
        source_corpus=source,
        overwrite=True,
    )
    second, _ = generate_degradation_distribution_corpus(
        second_dir,
        source_corpus=source,
        overwrite=True,
    )
    assert first.created_at == datetime(2026, 8, 13, tzinfo=UTC)
    assert first.created_at == second.created_at
    assert first.created_at.year == 2026
    assert len(first.cases) == 48
    assert {case.id for case in first.cases} == {case.id for case in second.cases}
    by_second = {case.id: case for case in second.cases}
    for case in first.cases:
        twin = by_second[case.id]
        assert case.input_sha256 == twin.input_sha256
        assert case.reference_sha256 == twin.reference_sha256
        assert case.degradation_steps == twin.degradation_steps
        assert "-sev" in case.id
        assert case.id.endswith("-m1")
    assert (first_dir / "corpus.json").read_text(encoding="utf-8") == (
        second_dir / "corpus.json"
    ).read_text(encoding="utf-8")
    holdout = (first_dir / "holdout.json").read_text(encoding="utf-8")
    assert '"consumed": false' in holdout
    assert '"final-test-only"' in holdout
    errors = validate_corpus_files(first_dir / "corpus.json", load_corpus(first_dir / "corpus.json"))
    assert errors == []


def test_holdout_sources_are_rejected(tmp_path: Path) -> None:
    source = _tiny_smoke(tmp_path)
    spec = load_distribution_spec(DEFAULT_SPEC_PATH)
    payload = spec.model_dump(mode="json")
    payload["content_families"] = ["portrait"]
    payload["holdout"]["sources"] = [{"id": "portrait-01", "note": "must not enter"}]
    spec_path = tmp_path / "poisoned.yaml"
    spec_path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    with pytest.raises(ValueError, match="Holdout sources must not enter"):
        generate_degradation_distribution_corpus(
            tmp_path / "blocked",
            source_corpus=source,
            spec_path=spec_path,
            overwrite=True,
        )


def test_cli_generate_degradation_distribution(tmp_path: Path) -> None:
    source = _tiny_smoke(tmp_path)
    out = tmp_path / "from-cli"
    result = CliRunner().invoke(
        app,
        [
            "corpus",
            "generate-degradation-distribution",
            "--output",
            str(out),
            "--source-corpus",
            str(source),
            "--overwrite",
        ],
    )
    assert result.exit_code == 0, result.output
    assert "degradation-distribution-v1" in result.stdout
    assert "Cases:    48" in result.stdout
    assert (out / "holdout.json").is_file()


def test_campaign_manifest_loads() -> None:
    root = Path(__file__).resolve().parents[1]
    manifest = load_campaign(root / "campaigns" / "degradation-distribution-v1.yaml")
    assert manifest.id == "degradation-distribution-v1"
    assert [item.id for item in manifest.benchmarks] == ["lanczos", "seedvr2-q8"]
    assert "matrix_slice" in manifest.judges
    text = load_campaign(root / "campaigns" / "degradation-distribution-text-ui.yaml")
    assert len(text.benchmarks[0].case_ids) == 6
    assert all(cid.startswith("text-ui-document-01-") for cid in text.benchmarks[0].case_ids)


def test_spec_rejects_future_schema() -> None:
    with pytest.raises(ValidationError):
        DegradationDistributionSpec.model_validate({"schema_version": 999})
