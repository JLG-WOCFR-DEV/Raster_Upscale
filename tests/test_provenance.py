from __future__ import annotations

from pathlib import Path

import pytest

from raster_upscale.benchmark.runner import BenchmarkRunner
from raster_upscale.corpus.generate import generate_smoke_corpus
from raster_upscale.manifests.repository import ManifestRepository
from raster_upscale.manifests.schema import ModelAssetRole
from raster_upscale.models.provenance import (
    build_reproducibility_record,
    fingerprint_path,
    unqualified_reproducibility,
)
from raster_upscale.runs.environment import collect_environment
from raster_upscale.runs.orchestrator import RunOrchestrator


def test_tree_fingerprint_is_content_addressed_and_path_stable(tmp_path: Path) -> None:
    first = tmp_path / "tree"
    first.mkdir()
    (first / "a.txt").write_text("alpha", encoding="utf-8")
    nested = first / "nested"
    nested.mkdir()
    (nested / "b.txt").write_text("beta", encoding="utf-8")

    before = fingerprint_path(
        first,
        asset_id="tree",
        role=ModelAssetRole.BASE_MODEL,
        source="test",
        revision="1.0.0",
    )
    after = fingerprint_path(
        first,
        asset_id="tree",
        role=ModelAssetRole.BASE_MODEL,
        source="test",
        revision="1.0.0",
    )
    assert before["digest_kind"] == "tree"
    assert before["sha256"] == after["sha256"]

    (nested / "b.txt").write_text("changed", encoding="utf-8")
    changed = fingerprint_path(
        first,
        asset_id="tree",
        role=ModelAssetRole.BASE_MODEL,
        source="test",
        revision="1.0.0",
    )
    assert changed["sha256"] != before["sha256"]


def test_external_model_without_worker_receipt_is_unqualified() -> None:
    manifest = ManifestRepository().get("mflux-seedvr2-3b")
    record = build_reproducibility_record(
        manifest=manifest,
        parent_environment=collect_environment().model_dump(mode="json"),
        model_path=None,
        model_path_sha256=None,
        loaded_model=object(),
    )

    assert record.reasons
    assert any("worker environment" in reason for reason in record.reasons)
    assert any("seedvr2-transformer" in reason for reason in record.reasons)


def test_qualified_gate_accepts_lanczos_and_rejects_unqualified_receipt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, corpus_path = generate_smoke_corpus(
        tmp_path / "corpus", cases_per_family=1, include_technical=False
    )
    session, _ = BenchmarkRunner().run(
        corpus_manifest=corpus_path,
        model_id="lanczos",
        output_root=tmp_path / "qualified",
        device="cpu",
        dtype="uint8",
        seed=42,
        parameters={},
        limit=1,
        require_qualified=True,
    )
    assert session.reproducibility_status == "qualified"
    assert session.provenance.assets[0].role == "code"

    monkeypatch.setattr(
        "raster_upscale.runs.orchestrator.build_reproducibility_record",
        lambda **_: unqualified_reproducibility("missing immutable tokenizer"),
    )
    with pytest.raises(ValueError, match="missing immutable tokenizer"):
        BenchmarkRunner(RunOrchestrator()).run(
            corpus_manifest=corpus_path,
            model_id="lanczos",
            output_root=tmp_path / "unqualified",
            device="cpu",
            dtype="uint8",
            seed=42,
            parameters={},
            limit=1,
            require_qualified=True,
        )
