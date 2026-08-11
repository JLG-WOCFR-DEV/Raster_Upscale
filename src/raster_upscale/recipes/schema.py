from __future__ import annotations

import hashlib
import json
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class UpscaleIntent(StrEnum):
    FAITHFUL = "faithful"
    RESTORE = "restore"
    CREATIVE_EXPERIMENTAL = "creative-experimental"


class RecipeDomain(StrEnum):
    PHOTO = "photo"
    PORTRAIT = "portrait"
    DOCUMENT_TEXT = "document-text"
    ILLUSTRATION_SCREEN = "illustration-screen"
    ARCHIVE = "archive"


class EngineBehavior(StrEnum):
    DETERMINISTIC = "deterministic"
    RESTORATION = "restoration"
    GENERATIVE = "generative"
    UNVERIFIED = "unverified"


class RecipePass(StrictModel):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    operation: Literal["lanczos-faithful-intermediate", "model-inference"]
    model_id: str | None = None
    artifact_role: Literal[
        "faithful-intermediate",
        "faithful-output",
        "restored-output",
        "creative-output",
    ]
    invention_allowed: bool = False
    reversible: Literal[True] = True
    parameters: dict[str, Any] = Field(default_factory=dict)


class UpscaleRecipe(StrictModel):
    schema_version: Literal[1] = 1
    document_type: Literal["upscale-recipe"] = "upscale-recipe"
    recipe_id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    recipe_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    intent: UpscaleIntent
    domain: RecipeDomain
    model_id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    model_manifest_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    engine_behavior: EngineBehavior
    parameters: dict[str, Any] = Field(default_factory=dict)
    passes: list[RecipePass] = Field(min_length=1)
    qualification_status: Literal["unqualified", "experimental"]
    recommendation_status: Literal["not-evaluated"] = "not-evaluated"
    warnings: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_contract(self) -> UpscaleRecipe:
        material = self.model_dump(
            mode="json",
            exclude={"recipe_hash"},
        )
        expected = recipe_sha256(material)
        if self.recipe_hash != expected:
            raise ValueError("recipe hash does not match its canonical contents")
        identifiers = [item.id for item in self.passes]
        if len(identifiers) != len(set(identifiers)):
            raise ValueError("recipe pass ids must be unique")
        creative = self.intent is UpscaleIntent.CREATIVE_EXPERIMENTAL
        if any(item.invention_allowed for item in self.passes) != creative:
            raise ValueError("recipe invention authorization does not match its intent")
        faithful = [item for item in self.passes if item.artifact_role == "faithful-intermediate"]
        if self.engine_behavior in {EngineBehavior.GENERATIVE, EngineBehavior.UNVERIFIED}:
            if not creative or len(faithful) != 1:
                raise ValueError(
                    "generative or unverified engines require one faithful intermediate"
                )
        elif faithful:
            raise ValueError("non-generative recipes cannot add a hidden faithful pass")
        if creative != (self.qualification_status == "experimental"):
            raise ValueError("creative recipes must remain experimental")
        return self


def recipe_sha256(material: dict[str, Any]) -> str:
    encoded = json.dumps(
        material,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
