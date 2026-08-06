"""Campaign manifest schema (reproducible multi-engine + multi-judge runs)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CampaignBenchmark(StrictModel):
    """One model configuration to run over the campaign corpus."""

    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    model: str
    device: str = "auto"
    dtype: str = "auto"
    seed: int | None = 42
    output_root: str
    parameters: dict[str, Any] = Field(default_factory=dict)
    case_ids: list[str] = Field(default_factory=list)
    families: list[str] = Field(default_factory=list)
    limit: int | None = None
    # Filled after run / for judge-only campaigns
    session_path: str | None = None


class CampaignManifest(StrictModel):
    schema_version: Literal[1] = 1
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    title: str
    description: str = ""
    corpus: str
    judges: list[str] = Field(
        default_factory=lambda: [
            "lpips",
            "redgradation",
            "ocr",
            "roi",
            "face_artifact",
            "scoreboard",
        ]
    )
    benchmarks: list[CampaignBenchmark] = Field(default_factory=list)
    evaluation_output: str = "evaluations/campaigns"
    # Directory of FUNSD/XFUND *.json entity annotations for annotation_ocr judge
    annotations_dir: str | None = None
    notes: str = ""
