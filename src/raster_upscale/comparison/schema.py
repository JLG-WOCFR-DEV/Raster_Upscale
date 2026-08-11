from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


ScalarMetric = float | int | str | bool | None


class WorkspaceAsset(StrictModel):
    path: str = Field(min_length=1)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    width: int = Field(gt=0)
    height: int = Field(gt=0)


class WorkspaceCandidate(StrictModel):
    candidate_id: str = Field(pattern=r"^candidate-[1-4]$")
    label: str = Field(min_length=1)
    session_id: str = Field(min_length=1)
    session_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    model_id: str = Field(min_length=1)
    parameters: dict[str, object] = Field(default_factory=dict)
    device: str
    requested_dtype: str
    actual_dtype: str | None = None
    precision_status: Literal["verified", "unverified"]
    reproducibility_status: Literal["qualified", "unqualified"]


class WorkspaceRoi(StrictModel):
    roi_id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    width: int = Field(gt=0)
    height: int = Field(gt=0)


class WorkspaceCandidateView(StrictModel):
    candidate_id: str
    output: WorkspaceAsset
    metrics: dict[str, ScalarMetric] = Field(default_factory=dict)
    roi_metrics: dict[str, dict[str, ScalarMetric]] = Field(default_factory=dict)


class WorkspaceCase(StrictModel):
    case_id: str = Field(min_length=1)
    family: str = Field(min_length=1)
    original: WorkspaceAsset
    reference: WorkspaceAsset | None = None
    candidates: list[WorkspaceCandidateView] = Field(min_length=2, max_length=4)
    rois: list[WorkspaceRoi] = Field(default_factory=list)


class ComparisonWorkspaceRecord(StrictModel):
    schema_version: Literal[1] = 1
    document_type: Literal["comparison-workspace"] = "comparison-workspace"
    workspace_id: str = Field(pattern=r"^workspace-[0-9a-f]{16}$")
    created_at: datetime
    source_corpus_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    candidates: list[WorkspaceCandidate] = Field(min_length=2, max_length=4)
    cases: list[WorkspaceCase] = Field(min_length=1)
    metric_ids: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    artifacts: dict[str, str] = Field(default_factory=dict)
