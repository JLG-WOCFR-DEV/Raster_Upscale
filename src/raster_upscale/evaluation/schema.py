from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class VoteChoice(StrEnum):
    LEFT = "left"
    TIE = "tie"
    RIGHT = "right"
    SKIP = "skip"


class EvaluationQuestion(StrictModel):
    id: str
    label: str
    description: str


class EvaluationAsset(StrictModel):
    path: str
    sha256: str
    width: int
    height: int


class EvaluationCandidateView(StrictModel):
    candidate_id: str
    asset: EvaluationAsset


class EvaluationItem(StrictModel):
    item_id: str
    case_id: str
    family: str
    view_id: str
    view_label: str
    source: EvaluationAsset
    reference: EvaluationAsset | None = None
    left: EvaluationCandidateView
    right: EvaluationCandidateView


class EvaluationRecord(StrictModel):
    schema_version: Literal[1] = 1
    evaluation_id: str
    created_at: datetime
    locale: Literal["en", "fr"]
    random_seed: int
    source_corpus_sha256: str
    questions: list[EvaluationQuestion]
    items: list[EvaluationItem]
    artifacts: dict[str, str] = Field(default_factory=dict)


class EvaluationSourceSession(StrictModel):
    candidate_id: str
    session_id: str
    model_id: str
    comparison_label: str
    session_sha256: str
    parameters: dict[str, object] = Field(default_factory=dict)
    device: str
    dtype: str


class EvaluationAnswerKey(StrictModel):
    schema_version: Literal[1] = 1
    evaluation_id: str
    source_sessions: list[EvaluationSourceSession]


class EvaluationAnswer(StrictModel):
    item_id: str
    responses: dict[str, VoteChoice] = Field(default_factory=dict)
    note: str = ""


class EvaluationSubmission(StrictModel):
    schema_version: Literal[1] = 1
    evaluation_id: str
    evaluator_id: str = "anonymous"
    exported_at: datetime
    answers: list[EvaluationAnswer]
