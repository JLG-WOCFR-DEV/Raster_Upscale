from __future__ import annotations

import json
from pathlib import Path
from typing import Final, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

MAX_ITEM_CONTRACT_BYTES: Final = 256 * 1024


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DesktopItemContract(StrictModel):
    schema_version: Literal[1] = 1
    item_order: list[str] | None = None
    item_param: list[str] = Field(default_factory=list)
    item_geometry: list[str] = Field(default_factory=list)
    item_format: list[str] = Field(default_factory=list)
    item_model: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_bounds(self) -> DesktopItemContract:
        total = (
            len(self.item_param)
            + len(self.item_geometry)
            + len(self.item_format)
            + len(self.item_model)
        )
        if self.item_order is not None and len(self.item_order) > 200:
            raise ValueError("item contract order exceeds 200 items")
        if total > 800:
            raise ValueError("item contract overlays exceed the bounded desktop budget")
        return self


def load_item_contract(path: Path) -> DesktopItemContract:
    resolved = path.expanduser().resolve()
    if not resolved.is_file() or resolved.is_symlink():
        raise ValueError(f"item contract is not a regular file: {path}")
    size = resolved.stat().st_size
    if size > MAX_ITEM_CONTRACT_BYTES:
        raise ValueError(
            f"item contract exceeds {MAX_ITEM_CONTRACT_BYTES} bytes: {size}"
        )
    try:
        payload = json.loads(resolved.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"item contract is not valid JSON: {error}") from error
    return DesktopItemContract.model_validate(payload)
