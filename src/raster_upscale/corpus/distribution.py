"""Versioned composed degradation distribution (S7 / R10).

The spec is the law: same YAML + same seed → same case ids, steps, and
file hashes. ``created_at`` is frozen on the spec, never ``datetime.now()``.
"""

from __future__ import annotations

import shutil
import zlib
from datetime import datetime
from pathlib import Path
from typing import Any, Literal, cast

import numpy as np
import yaml
from PIL import Image
from pydantic import BaseModel, ConfigDict, Field, model_validator

from raster_upscale import __version__
from raster_upscale.corpus.degradation_matrix import _save_case
from raster_upscale.corpus.degradations import apply_degradation
from raster_upscale.corpus.report import build_corpus_report
from raster_upscale.corpus.repository import load_corpus, save_corpus
from raster_upscale.corpus.schema import CorpusCase, CorpusManifest, DegradationStep
from raster_upscale.storage import write_json_atomic

DEFAULT_SPEC_PATH = (
    Path(__file__).resolve().parent / "builtin" / "degradation-distribution-v1.yaml"
)
CHAIN_TOKENS = frozenset(
    {"blur", "downsample", "noise", "compression", "resample_cycle"}
)
SEVERITIES = ("mild", "moderate", "severe")
Severity = Literal["mild", "moderate", "severe"]
HoldoutUsage = Literal["final-test-only"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FloatRange(StrictModel):
    min: float
    max: float

    @model_validator(mode="after")
    def ordered(self) -> FloatRange:
        if self.max < self.min:
            raise ValueError("range max must be >= min")
        return self


class IntRange(StrictModel):
    min: int
    max: int

    @model_validator(mode="after")
    def ordered(self) -> IntRange:
        if self.max < self.min:
            raise ValueError("range max must be >= min")
        return self


class SeverityFloatRange(StrictModel):
    mild: FloatRange
    moderate: FloatRange
    severe: FloatRange

    def for_severity(self, severity: Severity) -> FloatRange:
        return getattr(self, severity)


class SeverityIntRange(StrictModel):
    mild: IntRange
    moderate: IntRange
    severe: IntRange

    def for_severity(self, severity: Severity) -> IntRange:
        return getattr(self, severity)


class HoldoutSource(StrictModel):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    note: str = ""


class HoldoutSpec(StrictModel):
    usage: HoldoutUsage = "final-test-only"
    sources: list[HoldoutSource] = Field(default_factory=list)
    note: str


class BlurFamily(StrictModel):
    kinds: list[Literal["gaussian", "anisotropic"]] = Field(min_length=1)
    radius: SeverityFloatRange
    anisotropic_angle_deg: FloatRange
    anisotropic_ratio: FloatRange


class NoiseFamily(StrictModel):
    kinds: list[Literal["gaussian", "poisson"]] = Field(min_length=1)
    gaussian_sigma: SeverityFloatRange
    poisson_scale: SeverityFloatRange


class CompressionFamily(StrictModel):
    kinds: list[Literal["jpeg", "double_jpeg"]] = Field(min_length=1)
    quality: SeverityIntRange
    second_quality_delta: IntRange
    subsampling: list[int] = Field(min_length=1)

    @model_validator(mode="after")
    def quality_bounds(self) -> CompressionFamily:
        for name in SEVERITIES:
            band = self.quality.for_severity(cast(Severity, name))
            if band.min < 20 or band.max > 90:
                raise ValueError("JPEG quality bands must stay inside 20–90")
        if any(value not in {0, 1, 2} for value in self.subsampling):
            raise ValueError("JPEG subsampling must be 0, 1, or 2")
        return self


class ResampleFamily(StrictModel):
    down_filters: list[Literal["bicubic", "bilinear", "box"]] = Field(min_length=1)
    cycle_factor: SeverityFloatRange


class DegradationDistributionSpec(StrictModel):
    schema_version: Literal[1] = 1
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    title: str
    created_at: datetime
    seed: int
    description: str = ""
    scales: list[int] = Field(min_length=1)
    severities: list[Severity] = Field(min_length=1)
    content_families: list[str] = Field(min_length=1)
    medoids_per_stratum: int = Field(ge=1, le=8)
    blur: BlurFamily
    noise: NoiseFamily
    compression: CompressionFamily
    resample: ResampleFamily
    chain_templates: list[list[str]] = Field(min_length=1)
    real_corpora_excluded: list[str] = Field(default_factory=list)
    holdout: HoldoutSpec

    @model_validator(mode="after")
    def check_axes(self) -> DegradationDistributionSpec:
        if any(scale < 2 for scale in self.scales):
            raise ValueError("scales must be integers >= 2")
        for template in self.chain_templates:
            unknown = [token for token in template if token not in CHAIN_TOKENS]
            if unknown:
                raise ValueError(f"unknown chain tokens: {unknown}")
            if "downsample" not in template:
                raise ValueError("every chain template must include downsample")
        return self


def load_distribution_spec(path: Path) -> DegradationDistributionSpec:
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"Distribution spec must be a mapping: {path}")
    return DegradationDistributionSpec.model_validate(payload)


def generate_degradation_distribution_corpus(
    output_directory: Path,
    *,
    source_corpus: Path,
    spec_path: Path = DEFAULT_SPEC_PATH,
    seed: int | None = None,
    overwrite: bool = False,
) -> tuple[CorpusManifest, Path]:
    """Materialise the spec as a locked synthetic development corpus."""
    spec = load_distribution_spec(spec_path)
    if seed is not None:
        spec = spec.model_copy(update={"seed": seed})

    source_path = source_corpus.resolve()
    source = load_corpus(source_path)
    holdout_ids = {item.id for item in spec.holdout.sources}
    leaked = [case.id for case in source.cases if case.id in holdout_ids]
    if leaked:
        raise ValueError(
            "Holdout sources must not enter the development generator: " + ", ".join(leaked)
        )

    by_family = _group_source_cases(source.cases, spec.content_families)
    missing = [family for family in spec.content_families if family not in by_family]
    if missing:
        raise ValueError(f"Source corpus is missing content families: {missing}")

    output_directory = output_directory.resolve()
    if output_directory.exists() and any(output_directory.iterdir()):
        if not overwrite:
            raise FileExistsError(
                f"Corpus directory is not empty: {output_directory}; use --overwrite"
            )
        shutil.rmtree(output_directory)
    output_directory.mkdir(parents=True, exist_ok=True)

    cases: list[CorpusCase] = []
    families: set[str] = set()
    for family in spec.content_families:
        medoids = _select_medoids(by_family[family], source_path, spec.medoids_per_stratum)
        for medoid_index, base in enumerate(medoids, start=1):
            ref_path = base.resolve_reference(source_path)
            with Image.open(ref_path) as image:
                reference = image.convert("RGB")
                reference.load()
            for scale in spec.scales:
                for severity in spec.severities:
                    case_id = f"{base.id}-s{scale}-sev{severity}-m{medoid_index}"
                    case_seed = _case_seed(spec.seed, case_id)
                    rng = np.random.default_rng(case_seed)
                    steps = compose_distribution_steps(spec, scale=scale, severity=severity, rng=rng)
                    degraded = apply_degradation(reference, steps, seed=case_seed)
                    family_id = f"dist-{family}"
                    families.add(family_id)
                    cases.append(
                        _save_case(
                            output_directory,
                            case_id=case_id,
                            family=family_id,
                            title=f"{base.title} · ×{scale} · {severity} · m{medoid_index}",
                            description=(
                                f"Distribution v1 from {base.id}: scale ×{scale}, "
                                f"severity {severity}, medoid {medoid_index}."
                            ),
                            seed=case_seed,
                            reference=reference,
                            degraded=degraded,
                            steps=steps,
                            recipe_id=f"dist-s{scale}-sev{severity}-m{medoid_index}",
                            expected_scale=float(scale),
                            tags=[
                                "degradation-distribution",
                                f"source:{base.id}",
                                f"scale:{scale}",
                                f"severity:{severity}",
                                f"medoid:{medoid_index}",
                                f"family:{family}",
                                *base.tags,
                            ],
                        )
                    )

    manifest = CorpusManifest(
        id=spec.id,
        title=spec.title,
        created_at=spec.created_at,
        generator_version=__version__,
        seed=spec.seed,
        cases_per_family=len(spec.scales) * len(spec.severities) * spec.medoids_per_stratum,
        families=sorted(families),
        cases=cases,
    )
    manifest_path = output_directory / "corpus.json"
    save_corpus(manifest_path, manifest)
    build_corpus_report(manifest_path, manifest)
    _write_sidecar(output_directory, spec)
    return manifest, manifest_path


def compose_distribution_steps(
    spec: DegradationDistributionSpec,
    *,
    scale: int,
    severity: Severity,
    rng: np.random.Generator,
) -> list[DegradationStep]:
    template = _choice(rng, spec.chain_templates)
    steps: list[DegradationStep] = []
    for token in template:
        if token == "blur":
            steps.append(_sample_blur(spec.blur, severity, rng))
        elif token == "downsample":
            steps.append(
                DegradationStep(
                    operation="downsample",
                    parameters={
                        "factor": int(scale),
                        "resample": _choice(rng, spec.resample.down_filters),
                    },
                )
            )
        elif token == "noise":
            steps.append(_sample_noise(spec.noise, severity, rng))
        elif token == "compression":
            steps.append(_sample_compression(spec.compression, severity, rng))
        elif token == "resample_cycle":
            steps.append(_sample_resample_cycle(spec.resample, severity, rng))
        else:
            raise ValueError(f"Unknown chain token: {token}")
    return steps


def _write_sidecar(output_directory: Path, spec: DegradationDistributionSpec) -> None:
    spec_path = output_directory / "distribution-spec.yaml"
    spec_path.write_text(
        yaml.safe_dump(spec.model_dump(mode="json"), sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
    write_json_atomic(
        output_directory / "holdout.json",
        {
            "schema_version": 1,
            "usage": spec.holdout.usage,
            "consumed": False,
            "sources": [item.model_dump(mode="json") for item in spec.holdout.sources],
            "note": spec.holdout.note,
            "real_corpora_excluded": list(spec.real_corpora_excluded),
        },
    )


def _group_source_cases(
    cases: list[CorpusCase],
    families: list[str],
) -> dict[str, list[CorpusCase]]:
    wanted = set(families)
    grouped: dict[str, list[CorpusCase]] = {family: [] for family in families}
    for case in cases:
        if case.family in wanted:
            grouped[case.family].append(case)
    return {family: items for family, items in grouped.items() if items}


def _select_medoids(
    cases: list[CorpusCase],
    source_path: Path,
    count: int,
) -> list[CorpusCase]:
    if not cases:
        raise ValueError("Cannot select medoids from an empty family")
    if len(cases) <= count:
        return list(cases)
    features = [_case_features(case.resolve_reference(source_path)) for case in cases]
    centroid = np.mean(np.stack(features, axis=0), axis=0)
    ranked = sorted(
        range(len(cases)),
        key=lambda index: float(np.linalg.norm(features[index] - centroid)),
    )
    chosen = sorted(ranked[:count])
    return [cases[index] for index in chosen]


def _case_features(path: Path) -> np.ndarray:
    with Image.open(path) as image:
        gray = np.asarray(image.convert("L"), dtype=np.float32)
    mean = float(gray.mean())
    std = float(gray.std())
    dx = np.abs(np.diff(gray, axis=1)).mean() if gray.shape[1] > 1 else 0.0
    dy = np.abs(np.diff(gray, axis=0)).mean() if gray.shape[0] > 1 else 0.0
    return np.array([mean, std, float((dx + dy) / 2.0)], dtype=np.float64)


def _case_seed(spec_seed: int, case_id: str) -> int:
    return (int(spec_seed) + zlib.crc32(case_id.encode("ascii"))) & 0x7FFFFFFF


def _choice(rng: np.random.Generator, items: list[Any]) -> Any:
    return items[int(rng.integers(0, len(items)))]


def _sample_float(rng: np.random.Generator, band: FloatRange) -> float:
    if band.min == band.max:
        return float(band.min)
    return float(rng.uniform(band.min, band.max))


def _sample_int(rng: np.random.Generator, band: IntRange) -> int:
    return int(rng.integers(band.min, band.max + 1))


def _sample_blur(
    family: BlurFamily,
    severity: Severity,
    rng: np.random.Generator,
) -> DegradationStep:
    kind = _choice(rng, family.kinds)
    radius = _sample_float(rng, family.radius.for_severity(severity))
    if kind == "anisotropic":
        return DegradationStep(
            operation="anisotropic_blur",
            parameters={
                "radius": radius,
                "ratio": _sample_float(rng, family.anisotropic_ratio),
                "angle_deg": _sample_float(rng, family.anisotropic_angle_deg),
            },
        )
    return DegradationStep(operation="gaussian_blur", parameters={"radius": radius})


def _sample_noise(
    family: NoiseFamily,
    severity: Severity,
    rng: np.random.Generator,
) -> DegradationStep:
    kind = _choice(rng, family.kinds)
    if kind == "poisson":
        return DegradationStep(
            operation="poisson_noise",
            parameters={"scale": _sample_float(rng, family.poisson_scale.for_severity(severity))},
        )
    return DegradationStep(
        operation="gaussian_noise",
        parameters={
            "sigma": _sample_float(rng, family.gaussian_sigma.for_severity(severity)),
            "monochrome": bool(rng.random() < 0.5),
        },
    )


def _sample_compression(
    family: CompressionFamily,
    severity: Severity,
    rng: np.random.Generator,
) -> DegradationStep:
    kind = _choice(rng, family.kinds)
    quality = _sample_int(rng, family.quality.for_severity(severity))
    subsampling = int(_choice(rng, family.subsampling))
    if kind == "double_jpeg":
        delta = _sample_int(rng, family.second_quality_delta)
        second = min(90, max(20, quality + delta))
        return DegradationStep(
            operation="double_jpeg",
            parameters={
                "quality": quality,
                "second_quality": second,
                "subsampling": subsampling,
            },
        )
    return DegradationStep(
        operation="jpeg_roundtrip",
        parameters={"quality": quality, "subsampling": subsampling},
    )


def _sample_resample_cycle(
    family: ResampleFamily,
    severity: Severity,
    rng: np.random.Generator,
) -> DegradationStep:
    return DegradationStep(
        operation="resize_cycle",
        parameters={
            "factor": _sample_float(rng, family.cycle_factor.for_severity(severity)),
            "down": _choice(rng, family.down_filters),
            "up": _choice(rng, family.down_filters),
        },
    )
