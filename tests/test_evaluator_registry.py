from __future__ import annotations

from pathlib import Path

import pytest

from raster_upscale.metrics.evaluators import (
    EvaluatorCatalog,
    EvaluatorReproducibilityStatus,
    EvaluatorStatus,
    default_evaluator_registry,
)
from raster_upscale.metrics.registry import default_metric_registry


def test_evaluator_catalog_covers_every_metric_and_protocol_once() -> None:
    metrics = default_metric_registry().catalog
    evaluators = default_evaluator_registry()

    evaluators.validate_metric_catalog(
        {metric.id for metric in metrics.metrics},
        {metric.protocol for metric in metrics.metrics},
    )
    assert len(evaluators.catalog.evaluators) == 10
    assert all(
        evaluator.status is EvaluatorStatus.EXPLORATORY
        for evaluator in evaluators.catalog.evaluators
    )
    assert not any(
        evaluator.validation.frozen_test_fixtures
        for evaluator in evaluators.catalog.evaluators
    )
    ocr = next(
        evaluator
        for evaluator in evaluators.catalog.evaluators
        if evaluator.id == "paddleocr-text-v1"
    )
    assert ocr.reproducibility_status is EvaluatorReproducibilityStatus.INCOMPLETE
    assert any(asset.sha256 is None for asset in ocr.assets if asset.required)
    repository = Path(__file__).parents[1]
    for evaluator in evaluators.catalog.evaluators:
        for fixture in evaluator.validation.development_fixtures:
            assert (repository / fixture).is_file(), fixture


def test_evaluator_runtime_snapshot_keeps_versions_source_hashes_and_warnings() -> None:
    snapshot = default_evaluator_registry().snapshot()
    by_id = {record.evaluator_id: record for record in snapshot.evaluators}

    assert len(snapshot.catalog_sha256) == 64
    assert by_id["encoded-reference-v1"].package_versions["raster-upscale"] == "0.5.0"
    assert by_id["encoded-reference-v1"].source_sha256 is not None
    assert by_id["paddleocr-text-v1"].qualification_reasons
    lpips = next(
        evaluator
        for evaluator in default_evaluator_registry().catalog.evaluators
        if evaluator.id == "lpips-alex-v1"
    )
    assert {asset.sha256 for asset in lpips.assets} == {
        "df73285e35b22355a2df87cdb6b70b343713b667eddbda73e1977e0c860835c0",
        "7be5be791159472b1fbf3c69796f7cb30dca7ad8466c2df70058c37116cdee02",
    }


def test_human_calibrated_status_requires_frozen_evidence() -> None:
    catalog = default_evaluator_registry().catalog
    payload = catalog.model_dump(mode="json")
    payload["evaluators"][0]["status"] = "human-calibrated"

    with pytest.raises(ValueError, match="frozen-test fixtures"):
        EvaluatorCatalog.model_validate(payload)


def test_metric_profile_embeds_only_relevant_evaluator_manifests() -> None:
    registry = default_metric_registry()
    metadata = registry.profile_metadata(registry.profile("portrait-identity-v1"))
    evaluator_ids = {
        item["manifest"]["id"] for item in metadata["evaluators"]["evaluators"]
    }

    assert evaluator_ids == {"facenet-vggface2-roi-v1", "benchmark-wall-time-v1"}
