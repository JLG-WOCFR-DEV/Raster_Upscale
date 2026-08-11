from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ColorImageEvidence(StrictModel):
    role: Literal["output", "reference"]
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    width: int = Field(ge=1)
    height: int = Field(ge=1)
    mode: Literal["RGB"]
    bit_depth: Literal[8]
    icc_profile_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    icc_profile_bytes: int = Field(gt=0)
    profile_description: str = Field(min_length=1)
    profile_color_space: str = Field(min_length=1)
    profile_connection_space: str = Field(min_length=1)
    profile_version: float = Field(gt=0)


class ColorReferenceMetrics(StrictModel):
    delta_e_2000_mean: float = Field(ge=0)
    delta_e_2000_median: float = Field(ge=0)
    delta_e_2000_p95: float = Field(ge=0)
    delta_e_2000_max: float = Field(ge=0)
    linearized_srgb_mae: float = Field(ge=0)
    linearized_srgb_rmse: float = Field(ge=0)
    srgb_clip_fraction_delta: float = Field(ge=-1, le=1)


class ColorReferenceEvaluation(StrictModel):
    schema_version: Literal[1] = 1
    document_type: Literal["color-reference-evaluation"] = "color-reference-evaluation"
    created_at: datetime
    protocol: Literal["icc-lab-d50-deltae00-v1"] = "icc-lab-d50-deltae00-v1"
    calibration: Literal["uncalibrated"] = "uncalibrated"
    qualification_status: Literal["exploratory"] = "exploratory"
    transform_engine: Literal["Pillow-ImageCms-LittleCMS"] = "Pillow-ImageCms-LittleCMS"
    transform_engine_version: str = Field(min_length=1)
    rendering_intent: Literal["relative-colorimetric-bpc"] = "relative-colorimetric-bpc"
    lab_connection_space: Literal["CIELAB-D50-8bit"] = "CIELAB-D50-8bit"
    linear_comparison_space: Literal["ICC-to-sRGB-8bit-then-IEC-61966-2-1-EOTF"] = (
        "ICC-to-sRGB-8bit-then-IEC-61966-2-1-EOTF"
    )
    transform_precision_status: Literal["quantized-8-bit"] = "quantized-8-bit"
    output: ColorImageEvidence
    reference: ColorImageEvidence
    metrics: ColorReferenceMetrics
    limitations: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_pair(self) -> ColorReferenceEvaluation:
        if (self.output.width, self.output.height) != (
            self.reference.width,
            self.reference.height,
        ):
            raise ValueError("color evaluation images must have identical geometry")
        return self
