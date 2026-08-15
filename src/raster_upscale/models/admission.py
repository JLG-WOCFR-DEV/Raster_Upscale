from __future__ import annotations

import hashlib
import json
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from raster_upscale.image.io import sha256_file
from raster_upscale.manifests.schema import (
    ArtifactSpec,
    ModelAssetRole,
    ModelDomain,
    ModelManifest,
)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AdmissionEvidenceStatus(StrEnum):
    UNKNOWN = "unknown"
    DOCUMENTED = "documented"
    CONTRACT_TESTED = "contract-tested"
    MEASURED = "measured"
    NOT_APPLICABLE = "not-applicable"


class AdmissionCheckStatus(StrEnum):
    PASSED = "passed"
    WARNING = "warning"
    FAILED = "failed"


AdmissionCategory = Literal[
    "product",
    "code",
    "assets",
    "training-data",
    "platforms",
    "resources",
    "tiling",
    "determinism",
    "hallucination",
    "distribution",
]

EXPECTED_ADMISSION_CHECK_IDS = (
    "product.need",
    "code.provenance",
    "assets.provenance",
    "training-data.provenance",
    "platforms.providers",
    "resources.budget",
    "tiling.capacity",
    "determinism.evidence",
    "hallucination.risk",
    "distribution.rights",
)


class ProductNeedAssessment(StrictModel):
    problem: str = Field(min_length=1)
    target_users: list[str] = Field(min_length=1)
    domains: list[ModelDomain] = Field(min_length=1)
    current_gap: str = Field(min_length=1)
    evidence_status: AdmissionEvidenceStatus


class TrainingDataSource(StrictModel):
    name: str = Field(min_length=1)
    source: str = Field(min_length=1)
    revision: str = Field(min_length=1)
    license: str = Field(min_length=1)
    license_url: str = Field(min_length=1)


class TrainingDataAssessment(StrictModel):
    status: Literal["fully-documented", "partial", "undisclosed", "not-applicable"]
    sources: list[TrainingDataSource] = Field(default_factory=list)
    rationale: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_sources(self) -> TrainingDataAssessment:
        if self.status == "fully-documented" and not self.sources:
            raise ValueError("fully documented training data requires at least one source")
        if self.status == "not-applicable" and self.sources:
            raise ValueError("not-applicable training data cannot declare sources")
        return self


class PlatformTargetAssessment(StrictModel):
    platform: str = Field(pattern=r"^[a-z0-9][a-z0-9._-]*$")
    provider_id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    device: str = Field(min_length=1)
    evidence_status: AdmissionEvidenceStatus
    evidence_reference: str = Field(min_length=1)


class ResourceBudgetAssessment(StrictModel):
    max_disk_bytes: int | None = Field(ge=0)
    peak_host_ram_bytes: int | None = Field(ge=0)
    peak_vram_bytes: int | None = Field(ge=0)
    largest_tested_pixels: int | None = Field(ge=1)
    evidence_status: AdmissionEvidenceStatus
    evidence_reference: str = Field(min_length=1)


class TilingAssessment(StrictModel):
    strategy: Literal["pixel", "latent", "vae", "multiple", "not-required", "unknown"]
    max_tested_pixels: int | None = Field(ge=1)
    evidence_status: AdmissionEvidenceStatus
    protocol: str = Field(min_length=1)


class DeterminismAssessment(StrictModel):
    evidence_status: AdmissionEvidenceStatus
    repeat_count: int | None = Field(ge=2)
    equality: Literal["hash", "tolerance", "not-applicable", "unknown"]
    protocol: str = Field(min_length=1)


class HallucinationRiskAssessment(StrictModel):
    level: Literal["not-applicable", "unknown", "low", "medium", "high"]
    evidence_status: AdmissionEvidenceStatus
    protocol: str = Field(min_length=1)
    rationale: str = Field(min_length=1)


class ModelAdmissionAssessment(StrictModel):
    schema_version: Literal[1] = 1
    document_type: Literal["model-admission-assessment"] = "model-admission-assessment"
    model_id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    product_need: ProductNeedAssessment
    training_data: TrainingDataAssessment
    target_platforms: list[PlatformTargetAssessment] = Field(min_length=1)
    resources: ResourceBudgetAssessment
    tiling: TilingAssessment
    determinism: DeterminismAssessment
    hallucination_risk: HallucinationRiskAssessment
    distribution_intent: Literal["research-only", "local-download-commercial", "bundled-commercial"]

    @model_validator(mode="after")
    def validate_platforms(self) -> ModelAdmissionAssessment:
        identities = [(item.platform, item.provider_id) for item in self.target_platforms]
        if len(identities) != len(set(identities)):
            raise ValueError("admission target platform/provider pairs must be unique")
        return self


class AdmissionCheck(StrictModel):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9.-]*$")
    category: AdmissionCategory
    status: AdmissionCheckStatus
    detail: str = Field(min_length=1)
    evidence: dict[str, Any] = Field(default_factory=dict)


class ModelAdmissionReport(StrictModel):
    schema_version: Literal[1] = 1
    document_type: Literal["model-admission-report"] = "model-admission-report"
    model_id: str
    manifest_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    assessment_sha256: str = Field(
        pattern=r"^[0-9a-f]{64}$",
        description="SHA-256 of the exact assessment file bytes",
    )
    checks: list[AdmissionCheck] = Field(min_length=1)
    outcome: Literal["eligible-for-human-review", "research-external-only"]
    automatic_admission: Literal[False] = False
    blocking_checks: list[str]
    limitations: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_outcome(self) -> ModelAdmissionReport:
        check_ids = tuple(check.id for check in self.checks)
        if check_ids != EXPECTED_ADMISSION_CHECK_IDS:
            raise ValueError("admission report must contain every check exactly once in order")
        failed = [check.id for check in self.checks if check.status is AdmissionCheckStatus.FAILED]
        if failed != self.blocking_checks:
            raise ValueError("admission blocking checks disagree with failed checks")
        expected = "research-external-only" if failed else "eligible-for-human-review"
        if self.outcome != expected:
            raise ValueError("admission outcome disagrees with its checks")
        return self


def load_admission_assessment(path: Path) -> tuple[ModelAdmissionAssessment, str]:
    expanded = path.expanduser()
    if expanded.is_symlink():
        raise ValueError(f"admission assessment is not a regular file: {expanded}")
    resolved = expanded.resolve(strict=True)
    if not resolved.is_file():
        raise ValueError(f"admission assessment is not a regular file: {resolved}")
    payload = yaml.safe_load(resolved.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("admission assessment must contain a mapping")
    return ModelAdmissionAssessment.model_validate(payload), sha256_file(resolved)


def evaluate_model_admission(
    manifest: ModelManifest,
    assessment: ModelAdmissionAssessment,
    *,
    assessment_sha256: str,
) -> ModelAdmissionReport:
    if assessment.model_id != manifest.id:
        raise ValueError("admission assessment model_id does not match the manifest")
    checks = [
        _product_check(manifest, assessment),
        _code_check(manifest),
        _asset_check(manifest),
        _training_data_check(manifest, assessment),
        _platform_check(manifest, assessment),
        _resource_check(manifest, assessment),
        _tiling_check(manifest, assessment),
        _determinism_check(manifest, assessment),
        _hallucination_check(manifest, assessment),
        _distribution_check(manifest, assessment),
    ]
    blocking = [check.id for check in checks if check.status is AdmissionCheckStatus.FAILED]
    return ModelAdmissionReport(
        model_id=manifest.id,
        manifest_sha256=_manifest_sha256(manifest),
        assessment_sha256=assessment_sha256,
        checks=checks,
        outcome="research-external-only" if blocking else "eligible-for-human-review",
        blocking_checks=blocking,
        limitations=[
            "Eligibility does not admit, bundle, download, recommend, or qualify a model.",
            "Legal review, frozen quality gates, platform measurements, and human approval remain "
            "separate decisions.",
        ],
    )


def _product_check(
    manifest: ModelManifest,
    assessment: ModelAdmissionAssessment,
) -> AdmissionCheck:
    declared = set(assessment.product_need.domains)
    supported = set(manifest.model.domains)
    valid = (
        assessment.product_need.evidence_status
        in {AdmissionEvidenceStatus.DOCUMENTED, AdmissionEvidenceStatus.MEASURED}
        and declared <= supported
    )
    return _check(
        "product.need",
        "product",
        valid,
        "Product need is evidenced and its domains are supported by the manifest."
        if valid
        else "Product need is unknown or requests domains outside the manifest.",
        declared_domains=sorted(domain.value for domain in declared),
        supported_domains=sorted(domain.value for domain in supported),
        evidence_status=assessment.product_need.evidence_status.value,
    )


def _code_check(manifest: ModelManifest) -> AdmissionCheck:
    implementation = manifest.implementation
    internal = (
        implementation.repository is None
        and implementation.revision is not None
        and implementation.revision.startswith("raster-upscale-")
    )
    immutable = _immutable_revision(implementation.revision)
    valid = (
        bool(implementation.code_license.strip())
        and implementation.code_license.casefold() not in {"unknown", "tbd"}
        and (internal or (bool(implementation.repository) and immutable))
    )
    return _check(
        "code.provenance",
        "code",
        valid,
        "Implementation source, immutable revision, and code licence are explicit."
        if valid
        else "Implementation repository, immutable revision, or code licence is unresolved.",
        repository=implementation.repository,
        revision=implementation.revision,
        code_license=implementation.code_license,
        internal=internal,
    )


def _asset_check(manifest: ModelManifest) -> AdmissionCheck:
    assets = _required_assets(manifest)
    missing: list[dict[str, Any]] = []
    risky: list[str] = []
    for asset_id, role, artifact in assets:
        absent = [
            field
            for field, value in (
                ("source", artifact.source),
                ("revision", artifact.revision),
                ("sha256", artifact.sha256),
                ("filename", artifact.filename),
                ("size_bytes", artifact.size_bytes),
                ("license", artifact.license),
                ("license_url", artifact.license_url),
                ("serialization", artifact.serialization),
            )
            if value in {None, ""}
        ]
        if absent:
            missing.append({"asset_id": asset_id, "role": role.value, "missing": absent})
        if artifact.serialization in {"pickle", "other"}:
            risky.append(asset_id)
    valid = not missing and not risky
    return _check(
        "assets.provenance",
        "assets",
        valid,
        "Every required asset is pinned, sized, licensed, and uses an admitted serialization."
        if valid
        else "Required assets have incomplete provenance or a risky serialization.",
        required_count=len(assets),
        missing=missing,
        risky_serialization=risky,
    )


def _training_data_check(
    manifest: ModelManifest,
    assessment: ModelAdmissionAssessment,
) -> AdmissionCheck:
    not_learned = manifest.model.family in {"deterministic-resampler", "protocol-fixture"}
    valid = (
        assessment.training_data.status == "not-applicable"
        if not_learned
        else assessment.training_data.status == "fully-documented"
    )
    return _check(
        "training-data.provenance",
        "training-data",
        valid,
        "Training data provenance is explicit for this model family."
        if valid
        else "Learned-model training data is partial or undisclosed.",
        model_family=manifest.model.family,
        disclosure_status=assessment.training_data.status,
        source_count=len(assessment.training_data.sources),
    )


def _platform_check(
    manifest: ModelManifest,
    assessment: ModelAdmissionAssessment,
) -> AdmissionCheck:
    providers = {provider.id: provider for provider in manifest.runtime.providers}
    invalid: list[str] = []
    for target in assessment.target_platforms:
        provider = providers.get(target.provider_id)
        if (
            provider is None
            or provider.device != target.device
            or target.evidence_status
            not in {AdmissionEvidenceStatus.CONTRACT_TESTED, AdmissionEvidenceStatus.MEASURED}
        ):
            invalid.append(f"{target.platform}:{target.provider_id}")
    valid = not invalid
    return _check(
        "platforms.providers",
        "platforms",
        valid,
        "Every target maps to a declared provider with contract or measured evidence."
        if valid
        else "One or more target/provider pairs are undeclared or untested.",
        targets=[target.model_dump(mode="json") for target in assessment.target_platforms],
        invalid=invalid,
    )


def _resource_check(
    manifest: ModelManifest,
    assessment: ModelAdmissionAssessment,
) -> AdmissionCheck:
    assets = _required_assets(manifest)
    asset_sizes = [artifact.size_bytes for _, _, artifact in assets]
    expected_disk = sum(size for size in asset_sizes if size is not None)
    non_cpu = any(target.device != "cpu" for target in assessment.target_platforms)
    resource = assessment.resources
    valid = (
        resource.evidence_status is AdmissionEvidenceStatus.MEASURED
        and resource.max_disk_bytes is not None
        and resource.max_disk_bytes >= expected_disk
        and resource.peak_host_ram_bytes is not None
        and resource.largest_tested_pixels is not None
        and (not non_cpu or resource.peak_vram_bytes is not None)
    )
    return _check(
        "resources.budget",
        "resources",
        valid,
        "Disk, host memory, accelerator memory, and tested image size are measured."
        if valid
        else "Resource budgets are incomplete, unmeasured, or smaller than declared assets.",
        required_asset_bytes=expected_disk,
        non_cpu_target=non_cpu,
        assessment=resource.model_dump(mode="json"),
    )


def _tiling_check(
    manifest: ModelManifest,
    assessment: ModelAdmissionAssessment,
) -> AdmissionCheck:
    declared = manifest.model.tiling.model_dump(mode="json")
    supports_tiling = any(declared.values())
    evidence = assessment.tiling
    valid = (
        evidence.evidence_status is AdmissionEvidenceStatus.MEASURED
        and evidence.max_tested_pixels is not None
        and evidence.strategy != "unknown"
        if supports_tiling
        else evidence.strategy == "not-required"
        and evidence.evidence_status is AdmissionEvidenceStatus.NOT_APPLICABLE
    )
    return _check(
        "tiling.capacity",
        "tiling",
        valid,
        "Tiling capacity is measured or explicitly not required."
        if valid
        else "Tiling strategy or maximum tested image size is unresolved.",
        manifest=declared,
        assessment=evidence.model_dump(mode="json"),
    )


def _determinism_check(
    manifest: ModelManifest,
    assessment: ModelAdmissionAssessment,
) -> AdmissionCheck:
    evidence = assessment.determinism
    valid = (
        evidence.evidence_status is AdmissionEvidenceStatus.MEASURED
        and evidence.repeat_count is not None
        and evidence.repeat_count >= 3
        and evidence.equality in {"hash", "tolerance"}
        if manifest.model.deterministic_seed
        else evidence.evidence_status
        in {AdmissionEvidenceStatus.MEASURED, AdmissionEvidenceStatus.NOT_APPLICABLE}
    )
    return _check(
        "determinism.evidence",
        "determinism",
        valid,
        "The determinism claim is backed by repeated measurements."
        if valid
        else "Declared determinism lacks at least three measured repetitions.",
        manifest_claim=manifest.model.deterministic_seed,
        assessment=evidence.model_dump(mode="json"),
    )


def _hallucination_check(
    manifest: ModelManifest,
    assessment: ModelAdmissionAssessment,
) -> AdmissionCheck:
    evidence = assessment.hallucination_risk
    not_applicable = manifest.model.family in {"deterministic-resampler", "protocol-fixture"}
    valid = (
        evidence.level == "not-applicable"
        and evidence.evidence_status is AdmissionEvidenceStatus.NOT_APPLICABLE
        if not_applicable
        else evidence.level not in {"unknown", "not-applicable"}
        and evidence.evidence_status is AdmissionEvidenceStatus.MEASURED
    )
    return _check(
        "hallucination.risk",
        "hallucination",
        valid,
        "Hallucination risk is measured or genuinely not applicable."
        if valid
        else "Hallucination risk is unknown or lacks a measured protocol.",
        model_family=manifest.model.family,
        assessment=evidence.model_dump(mode="json"),
    )


def _distribution_check(
    manifest: ModelManifest,
    assessment: ModelAdmissionAssessment,
) -> AdmissionCheck:
    assets = _required_assets(manifest)
    intent = assessment.distribution_intent
    if intent == "research-only":
        valid = False
        detail = "Assessment intentionally limits the model to external research."
    elif intent == "bundled-commercial":
        valid = all(
            artifact.redistributable is True and artifact.commercial_use is True
            for _, _, artifact in assets
        )
        detail = (
            "Every required asset permits commercial redistribution."
            if valid
            else "Bundling lacks explicit commercial redistribution rights for every asset."
        )
    else:
        valid = all(artifact.commercial_use is True for _, _, artifact in assets)
        detail = (
            "Every required asset permits the assessed commercial local-download use."
            if valid
            else "Commercial-use status is unresolved for one or more required assets."
        )
    return _check(
        "distribution.rights",
        "distribution",
        valid,
        detail,
        intent=intent,
        required_assets=[asset_id for asset_id, _, _ in assets],
    )


def _check(
    check_id: str,
    category: AdmissionCategory,
    valid: bool,
    detail: str,
    **evidence: Any,
) -> AdmissionCheck:
    return AdmissionCheck(
        id=check_id,
        category=category,
        status=AdmissionCheckStatus.PASSED if valid else AdmissionCheckStatus.FAILED,
        detail=detail,
        evidence=evidence,
    )


def _required_assets(
    manifest: ModelManifest,
) -> list[tuple[str, ModelAssetRole, ArtifactSpec]]:
    if manifest.assets:
        return [(asset.id, asset.role, asset) for asset in manifest.assets if asset.required]
    assets: list[tuple[str, ModelAssetRole, ArtifactSpec]] = []
    if manifest.checkpoint is not None and manifest.checkpoint.required:
        assets.append(("checkpoint", ModelAssetRole.CHECKPOINT, manifest.checkpoint))
    assets.extend(
        (f"base-model-{index}", ModelAssetRole.BASE_MODEL, asset)
        for index, asset in enumerate(manifest.base_models, start=1)
        if asset.required
    )
    return assets


def _immutable_revision(revision: str | None) -> bool:
    return bool(revision and revision.casefold() not in {"main", "master", "latest", "head"})


def _manifest_sha256(manifest: ModelManifest) -> str:
    payload = json.dumps(
        manifest.model_dump(mode="json"),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()
