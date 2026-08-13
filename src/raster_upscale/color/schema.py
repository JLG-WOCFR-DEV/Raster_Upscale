from __future__ import annotations

from copy import deepcopy
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ColorImageEvidence(StrictModel):
    role: Literal["output", "reference"]
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    width: int = Field(ge=1)
    height: int = Field(ge=1)
    mode: Literal["RGB"]
    bit_depth: Literal[8, 16]
    native_encoding: Literal["uint8", "uint16"]
    icc_profile_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    icc_profile_bytes: int = Field(gt=0)
    profile_description: str = Field(min_length=1)
    profile_color_space: str = Field(min_length=1)
    profile_connection_space: str = Field(min_length=1)
    profile_version: float = Field(gt=0)
    profile_class: Literal["matrix-shaper"] = "matrix-shaper"


class ColorReferenceMetrics(StrictModel):
    delta_e_2000_mean: float = Field(ge=0)
    delta_e_2000_median: float = Field(ge=0)
    delta_e_2000_p95: float = Field(ge=0)
    delta_e_2000_max: float = Field(ge=0)
    xyz_d50_mae: float | None = Field(default=None, ge=0)
    xyz_d50_rmse: float | None = Field(default=None, ge=0)
    linearized_srgb_mae: float = Field(ge=0)
    linearized_srgb_rmse: float = Field(ge=0)
    srgb_clip_fraction_delta: float = Field(ge=-1, le=1)


class ColorReferenceEvaluation(StrictModel):
    schema_version: Literal[2] = 2
    document_type: Literal["color-reference-evaluation"] = "color-reference-evaluation"
    created_at: datetime
    protocol: Literal["icc-lab-d50-deltae00-v1", "icc-lab-d50-deltae00-v2"] = (
        "icc-lab-d50-deltae00-v2"
    )
    calibration: Literal["uncalibrated"] = "uncalibrated"
    qualification_status: Literal["exploratory"] = "exploratory"
    transform_engine: Literal["Pillow-ImageCms-LittleCMS", "matrix-shaper-float64"]
    transform_engine_version: str = Field(min_length=1)
    rendering_intent: Literal["relative-colorimetric-bpc", "relative-colorimetric"]
    lab_connection_space: Literal["CIELAB-D50-8bit", "CIELAB-D50-float64"]
    linear_comparison_space: Literal[
        "ICC-to-sRGB-8bit-then-IEC-61966-2-1-EOTF",
        "ICC-matrix-XYZ-D50-float64",
    ]
    transform_precision_status: Literal["quantized-8-bit", "float64-lab"]
    output: ColorImageEvidence
    reference: ColorImageEvidence
    metrics: ColorReferenceMetrics
    limitations: list[str] = Field(min_length=1)

    @model_validator(mode="before")
    @classmethod
    def migrate_legacy_payload(cls, value: Any) -> Any:
        if not isinstance(value, dict):
            return value
        version = value.get("schema_version", 2)
        if isinstance(version, bool) or not isinstance(version, int):
            raise ValueError(f"color evaluation schema_version must be an integer, got {version!r}")
        if version > 2:
            raise ValueError(
                f"color evaluation schema_version {version} is newer than supported version 2"
            )
        if version < 1:
            raise ValueError(f"unsupported color evaluation schema_version {version}")
        if version == 1:
            return _migrate_v1_to_v2(value)
        return value

    @model_validator(mode="after")
    def validate_pair(self) -> ColorReferenceEvaluation:
        if (self.output.width, self.output.height) != (
            self.reference.width,
            self.reference.height,
        ):
            raise ValueError("color evaluation images must have identical geometry")
        if self.transform_precision_status == "float64-lab":
            if self.metrics.xyz_d50_mae is None or self.metrics.xyz_d50_rmse is None:
                raise ValueError("float64 color evaluations require XYZ D50 metrics")
            if self.protocol != "icc-lab-d50-deltae00-v2":
                raise ValueError("float64 color evaluations must use protocol v2")
        if self.transform_precision_status == "quantized-8-bit" and (
            self.output.bit_depth != 8 or self.reference.bit_depth != 8
        ):
            raise ValueError("legacy quantized color evaluations are 8-bit only")
        return self


def _migrate_v1_to_v2(value: dict[str, Any]) -> dict[str, Any]:
    migrated = deepcopy(value)
    migrated["schema_version"] = 2
    migrated.setdefault("document_type", "color-reference-evaluation")
    migrated.setdefault("protocol", "icc-lab-d50-deltae00-v1")
    migrated.setdefault("transform_engine", "Pillow-ImageCms-LittleCMS")
    migrated.setdefault("rendering_intent", "relative-colorimetric-bpc")
    migrated.setdefault("lab_connection_space", "CIELAB-D50-8bit")
    migrated.setdefault(
        "linear_comparison_space",
        "ICC-to-sRGB-8bit-then-IEC-61966-2-1-EOTF",
    )
    migrated.setdefault("transform_precision_status", "quantized-8-bit")
    for role in ("output", "reference"):
        image = migrated.get(role)
        if not isinstance(image, dict):
            raise ValueError(f"legacy color evaluation is missing {role} evidence")
        image.setdefault("native_encoding", "uint8")
        image.setdefault("profile_class", "matrix-shaper")
        if image.get("bit_depth") not in {8, None}:
            raise ValueError("legacy color evaluations cannot claim a non-8-bit source")
        image["bit_depth"] = 8
    metrics = migrated.get("metrics")
    if not isinstance(metrics, dict):
        raise ValueError("legacy color evaluation is missing metrics")
    metrics.setdefault("xyz_d50_mae", None)
    metrics.setdefault("xyz_d50_rmse", None)
    limitations = list(migrated.get("limitations") or [])
    note = (
        "Migrated from color-reference-evaluation v1; XYZ D50 metrics were not recorded "
        "and remain absent."
    )
    if note not in limitations:
        limitations.append(note)
    migrated["limitations"] = limitations
    return migrated


class ColorTransportObservation(StrictModel):
    source_bit_depth: Literal[8, 16]
    normalized_bit_depth: int | None = Field(default=None, ge=1)
    output_bit_depth: Literal[8, 16]
    source_icc_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    output_icc_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    icc_preserved: bool
    bit_depth_preserved: bool
    quantization_16_to_8: bool


class ColorPatchObservation(StrictModel):
    patch_id: str = Field(min_length=1)
    encoded_rgb: tuple[int, int, int]
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    width: int = Field(ge=1)
    height: int = Field(ge=1)
    delta_e_2000_mean: float = Field(ge=0)
    delta_e_2000_max: float = Field(ge=0)
    xyz_d50_mae: float | None = Field(default=None, ge=0)


class ColorEngineRoundtrip(StrictModel):
    schema_version: Literal[1] = 1
    document_type: Literal["color-engine-roundtrip"] = "color-engine-roundtrip"
    created_at: datetime
    protocol: Literal["engine-color-roundtrip-v1"] = "engine-color-roundtrip-v1"
    calibration: Literal["uncalibrated"] = "uncalibrated"
    qualification_status: Literal["exploratory"] = "exploratory"
    engine: str = Field(min_length=1)
    run_id: str = Field(min_length=1)
    profile_name: Literal["srgb", "display-p3", "adobe-rgb"]
    source_bit_depth: Literal[8, 16]
    scale: int = Field(ge=1)
    color_protocol: Literal["icc-lab-d50-deltae00-v2"] = "icc-lab-d50-deltae00-v2"
    transport: ColorTransportObservation
    interior_delta_e_2000_mean: float = Field(ge=0)
    interior_delta_e_2000_max: float = Field(ge=0)
    interior_xyz_d50_mae: float | None = Field(default=None, ge=0)
    patches: list[ColorPatchObservation] = Field(min_length=1)
    artifacts: dict[str, str] = Field(default_factory=dict)
    limitations: list[str] = Field(min_length=1)

    @model_validator(mode="before")
    @classmethod
    def reject_future_versions(cls, value: Any) -> Any:
        if not isinstance(value, dict):
            return value
        version = value.get("schema_version", 1)
        if isinstance(version, bool) or not isinstance(version, int):
            raise ValueError(f"color roundtrip schema_version must be an integer, got {version!r}")
        if version > 1:
            raise ValueError(
                f"color roundtrip schema_version {version} is newer than supported version 1"
            )
        if version < 1:
            raise ValueError(f"unsupported color roundtrip schema_version {version}")
        return value


class ColorRoundtripCandidate(StrictModel):
    label: str = Field(min_length=1)
    engine: str = Field(min_length=1)
    run_id: str = Field(min_length=1)
    report_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    interior_delta_e_2000_mean: float = Field(ge=0)
    interior_delta_e_2000_max: float = Field(ge=0)
    icc_preserved: bool


class ColorPatchComparison(StrictModel):
    patch_id: str = Field(min_length=1)
    encoded_rgb: tuple[int, int, int]
    delta_e_2000_mean: list[float] = Field(min_length=2, max_length=4)
    delta_e_2000_max: list[float] = Field(min_length=2, max_length=4)
    xyz_d50_mae: list[float | None] = Field(min_length=2, max_length=4)

    @model_validator(mode="after")
    def validate_series_length(self) -> ColorPatchComparison:
        if not (len(self.delta_e_2000_mean) == len(self.delta_e_2000_max) == len(self.xyz_d50_mae)):
            raise ValueError("patch comparison series must have identical lengths")
        return self


class ColorEngineRoundtripComparison(StrictModel):
    schema_version: Literal[1] = 1
    document_type: Literal["color-engine-roundtrip-comparison"] = (
        "color-engine-roundtrip-comparison"
    )
    created_at: datetime
    protocol: Literal["engine-color-roundtrip-compare-v1"] = "engine-color-roundtrip-compare-v1"
    calibration: Literal["uncalibrated"] = "uncalibrated"
    qualification_status: Literal["exploratory"] = "exploratory"
    profile_name: Literal["srgb", "display-p3", "adobe-rgb"]
    source_bit_depth: Literal[8, 16]
    scale: int = Field(ge=1)
    candidates: list[ColorRoundtripCandidate] = Field(min_length=2, max_length=4)
    patches: list[ColorPatchComparison] = Field(min_length=1)
    limitations: list[str] = Field(min_length=1)

    @model_validator(mode="before")
    @classmethod
    def reject_future_versions(cls, value: Any) -> Any:
        if not isinstance(value, dict):
            return value
        version = value.get("schema_version", 1)
        if isinstance(version, bool) or not isinstance(version, int):
            raise ValueError(
                f"color roundtrip comparison schema_version must be an integer, got {version!r}"
            )
        if version > 1:
            raise ValueError(
                "color roundtrip comparison schema_version "
                f"{version} is newer than supported version 1"
            )
        if version < 1:
            raise ValueError(f"unsupported color roundtrip comparison schema_version {version}")
        return value

    @model_validator(mode="after")
    def validate_patch_width(self) -> ColorEngineRoundtripComparison:
        expected = len(self.candidates)
        for patch in self.patches:
            if len(patch.delta_e_2000_mean) != expected:
                raise ValueError("each patch series must match the candidate count")
        return self
