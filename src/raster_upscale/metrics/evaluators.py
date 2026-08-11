from __future__ import annotations

import hashlib
import importlib.metadata
import importlib.util
import json
from enum import StrEnum
from functools import lru_cache
from importlib.resources import files
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from raster_upscale.image.io import sha256_file


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EvaluatorStatus(StrEnum):
    EXPLORATORY = "exploratory"
    HUMAN_CALIBRATED = "human-calibrated"
    REJECTED = "rejected"


class EvaluatorReproducibilityStatus(StrEnum):
    DECLARED_PINS = "declared-pins"
    INCOMPLETE = "incomplete"


class OfficialParityStatus(StrEnum):
    VERIFIED = "verified"
    PENDING = "pending"
    NOT_APPLICABLE = "not-applicable"


class EvaluatorPackageSpec(StrictModel):
    distribution: str
    version_constraint: str
    repository: str
    revision: str
    license: str


class EvaluatorAssetSpec(StrictModel):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    role: Literal["feature-weights", "metric-weights", "detector", "recognizer", "classifier"]
    source: str
    revision: str | None = None
    sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    size_bytes: int | None = Field(default=None, ge=1)
    license: str
    serialization: Literal["torch-pickle", "paddle-directory", "other"]
    required: bool = True


class EvaluatorPreprocessingSpec(StrictModel):
    exif_orientation: Literal["applied", "ignored", "not-applicable"]
    input_space: str
    transfer: str
    channels: str
    value_range: str
    resize: str
    crop_alignment: str
    normalization: str


class EvaluatorExecutionSpec(StrictModel):
    dtype: str
    device: str
    deterministic: str
    aggregation: str
    missing_data: str


class EvaluatorValidationSpec(StrictModel):
    official_reference: str | None = None
    official_parity: OfficialParityStatus
    development_fixtures: list[str] = Field(default_factory=list)
    frozen_test_fixtures: list[str] = Field(default_factory=list)
    human_calibration_evidence: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_partitions(self) -> EvaluatorValidationSpec:
        overlap = set(self.development_fixtures) & set(self.frozen_test_fixtures)
        if overlap:
            raise ValueError(f"development and frozen-test fixtures overlap: {sorted(overlap)}")
        return self


class EvaluatorManifest(StrictModel):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*-v[1-9][0-9]*$")
    status: EvaluatorStatus
    reproducibility_status: EvaluatorReproducibilityStatus
    qualification_reasons: list[str] = Field(default_factory=list)
    protocol_ids: list[str] = Field(min_length=1)
    metric_ids: list[str] = Field(min_length=1)
    source_module: str
    source_revision: str
    packages: list[EvaluatorPackageSpec] = Field(min_length=1)
    assets: list[EvaluatorAssetSpec] = Field(default_factory=list)
    preprocessing: EvaluatorPreprocessingSpec
    execution: EvaluatorExecutionSpec
    validation: EvaluatorValidationSpec
    notes: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_qualification(self) -> EvaluatorManifest:
        if len(self.protocol_ids) != len(set(self.protocol_ids)):
            raise ValueError("evaluator protocol ids must be unique")
        if len(self.metric_ids) != len(set(self.metric_ids)):
            raise ValueError("evaluator metric ids must be unique")
        if self.reproducibility_status is EvaluatorReproducibilityStatus.DECLARED_PINS:
            missing = [asset.id for asset in self.assets if asset.required and not asset.sha256]
            if missing:
                raise ValueError(f"declared-pins evaluator has unpinned assets: {missing}")
        elif not self.qualification_reasons:
            raise ValueError("incomplete evaluator requires qualification reasons")
        if self.status is EvaluatorStatus.HUMAN_CALIBRATED:
            if not self.validation.frozen_test_fixtures:
                raise ValueError("human-calibrated evaluator requires frozen-test fixtures")
            if not self.validation.human_calibration_evidence:
                raise ValueError("human-calibrated evaluator requires calibration evidence")
            if self.validation.official_parity is OfficialParityStatus.PENDING:
                raise ValueError("human-calibrated evaluator cannot have pending official parity")
        if self.status is EvaluatorStatus.REJECTED and not self.qualification_reasons:
            raise ValueError("rejected evaluator requires reasons")
        return self


class EvaluatorCatalog(StrictModel):
    schema_version: Literal[1] = 1
    evaluators: list[EvaluatorManifest] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_catalog(self) -> EvaluatorCatalog:
        evaluator_ids = [evaluator.id for evaluator in self.evaluators]
        if len(evaluator_ids) != len(set(evaluator_ids)):
            raise ValueError("evaluator ids must be unique")
        protocols = [protocol for evaluator in self.evaluators for protocol in evaluator.protocol_ids]
        if len(protocols) != len(set(protocols)):
            raise ValueError("protocol ids must map to exactly one evaluator")
        metrics = [metric for evaluator in self.evaluators for metric in evaluator.metric_ids]
        if len(metrics) != len(set(metrics)):
            raise ValueError("metric ids must map to exactly one evaluator")
        return self


class EvaluatorRuntimeRecord(StrictModel):
    evaluator_id: str
    status: EvaluatorStatus
    reproducibility_status: EvaluatorReproducibilityStatus
    package_versions: dict[str, str | None]
    source_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    qualification_reasons: list[str]


class EvaluatorSnapshot(StrictModel):
    schema_version: Literal[1] = 1
    catalog_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    evaluators: list[EvaluatorRuntimeRecord]


class EvaluatorRegistry:
    def __init__(self, catalog: EvaluatorCatalog, *, catalog_sha256: str) -> None:
        self.catalog = catalog
        self.catalog_sha256 = catalog_sha256
        self._by_metric = {
            metric_id: evaluator
            for evaluator in catalog.evaluators
            for metric_id in evaluator.metric_ids
        }
        self._by_protocol = {
            protocol_id: evaluator
            for evaluator in catalog.evaluators
            for protocol_id in evaluator.protocol_ids
        }

    def validate_metric_catalog(self, metric_ids: set[str], protocol_ids: set[str]) -> None:
        missing_metrics = sorted(metric_ids - set(self._by_metric))
        extra_metrics = sorted(set(self._by_metric) - metric_ids)
        missing_protocols = sorted(protocol_ids - set(self._by_protocol))
        extra_protocols = sorted(set(self._by_protocol) - protocol_ids)
        if missing_metrics or extra_metrics or missing_protocols or extra_protocols:
            raise ValueError(
                "evaluator/metric registry mismatch: "
                f"missing_metrics={missing_metrics}, extra_metrics={extra_metrics}, "
                f"missing_protocols={missing_protocols}, extra_protocols={extra_protocols}"
            )

    def metadata_for_metrics(self, metric_ids: list[str]) -> dict[str, object]:
        evaluators = {
            self._by_metric[metric_id].id: self._by_metric[metric_id]
            for metric_id in metric_ids
            if metric_id in self._by_metric
        }
        return {
            "schema_version": self.catalog.schema_version,
            "catalog_sha256": self.catalog_sha256,
            "evaluators": [
                {
                    "manifest": evaluator.model_dump(mode="json"),
                    "runtime": _runtime_record(evaluator).model_dump(mode="json"),
                }
                for evaluator in evaluators.values()
            ],
        }

    def snapshot(self) -> EvaluatorSnapshot:
        return EvaluatorSnapshot(
            catalog_sha256=self.catalog_sha256,
            evaluators=[_runtime_record(evaluator) for evaluator in self.catalog.evaluators],
        )


def _runtime_record(evaluator: EvaluatorManifest) -> EvaluatorRuntimeRecord:
    versions = {
        package.distribution: _package_version(package.distribution)
        for package in evaluator.packages
    }
    reasons = list(evaluator.qualification_reasons)
    missing_packages = sorted(name for name, version in versions.items() if version is None)
    if missing_packages:
        reasons.append(f"missing packages: {', '.join(missing_packages)}")
    source_sha256 = _module_sha256(evaluator.source_module)
    if source_sha256 is None:
        reasons.append(f"source module {evaluator.source_module!r} is not hashable")
    return EvaluatorRuntimeRecord(
        evaluator_id=evaluator.id,
        status=evaluator.status,
        reproducibility_status=evaluator.reproducibility_status,
        package_versions=versions,
        source_sha256=source_sha256,
        qualification_reasons=list(dict.fromkeys(reasons)),
    )


def _package_version(distribution: str) -> str | None:
    try:
        return importlib.metadata.version(distribution)
    except importlib.metadata.PackageNotFoundError:
        return None


def _module_sha256(module: str) -> str | None:
    spec = importlib.util.find_spec(module)
    if spec is None or spec.origin is None:
        return None
    path = Path(spec.origin)
    return sha256_file(path) if path.is_file() else None


@lru_cache(maxsize=1)
def default_evaluator_registry() -> EvaluatorRegistry:
    resource = files("raster_upscale.metrics.builtin").joinpath("evaluators-v1.yaml")
    raw = resource.read_text(encoding="utf-8")
    payload = yaml.safe_load(raw)
    if not isinstance(payload, dict):
        raise ValueError("built-in evaluator registry must contain a mapping")
    catalog = EvaluatorCatalog.model_validate(payload)
    canonical = json.dumps(catalog.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    return EvaluatorRegistry(
        catalog,
        catalog_sha256=hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
    )
