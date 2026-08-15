from __future__ import annotations

from datetime import datetime
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RegionOfInterest(StrictModel):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    label: str
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    width: int = Field(gt=0)
    height: int = Field(gt=0)


class DegradationStep(StrictModel):
    operation: str
    parameters: dict[str, Any] = Field(default_factory=dict)


class CorpusCase(StrictModel):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    family: str
    title: str
    description: str
    seed: int
    reference_path: str
    input_path: str
    reference_sha256: str
    input_sha256: str
    reference_width: int
    reference_height: int
    input_width: int
    input_height: int
    expected_scale: float
    recipe_id: str
    degradation_steps: list[DegradationStep] = Field(default_factory=list)
    rois: list[RegionOfInterest] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    technical_checks: list[str] = Field(default_factory=list)

    @field_validator("reference_path", "input_path", mode="before")
    @classmethod
    def normalize_legacy_artifact_paths(cls, value: Any) -> Any:
        return value.replace("\\", "/") if isinstance(value, str) else value

    def resolve_reference(self, manifest_path: Path) -> Path:
        return _resolve_corpus_path(manifest_path, self.reference_path)

    def resolve_input(self, manifest_path: Path) -> Path:
        return _resolve_corpus_path(manifest_path, self.input_path)


class CorpusManifest(StrictModel):
    schema_version: Literal[1] = 1
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    title: str
    created_at: datetime
    generator_version: str
    seed: int
    cases_per_family: int
    families: list[str]
    cases: list[CorpusCase]


class CorpusPathError(ValueError):
    """Raised when a corpus artifact path escapes the corpus root."""


def _resolve_corpus_path(manifest_path: Path, relative: str) -> Path:
    """Resolve an artifact path and require it to stay under the corpus directory."""
    if not relative or relative.strip() != relative:
        raise CorpusPathError(f"Invalid corpus artifact path: {relative!r}")
    posix = PurePosixPath(relative.replace("\\", "/"))
    windows = PureWindowsPath(relative)
    if posix.is_absolute() or windows.is_absolute() or windows.drive or ".." in posix.parts:
        raise CorpusPathError(
            f"Corpus artifact path must be relative and stay under the corpus root: {relative!r}"
        )
    root = manifest_path.parent.resolve()
    candidate = (root / posix).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise CorpusPathError(
            f"Corpus artifact path escapes the corpus root: {relative!r}"
        ) from exc
    return candidate
