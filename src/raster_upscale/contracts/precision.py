"""End-to-end pixel-precision contract, separate from neural runtime dtype.

R1 freezes source, working-space, compute, master and delivery layers. It does
not activate a 16-bit GUI, widen the production 8-bit guard, or treat
``request.dtype`` as proof that native samples were conserved.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from raster_upscale.color.linear import parse_linear_rgb_profile
from raster_upscale.image.native import MAX_NATIVE_PIXELS

NATIVE16_MAX_FILE_BYTES = 256 * 1024 * 1024
PIXEL_DTYPE_ALIASES = frozenset({"uint16", "native16", "png16", "tiff16"})
LOSSY_DELIVERY_FORMATS = frozenset({"jpeg", "jpg", "webp"})


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PixelEncoding(StrEnum):
    UINT8 = "uint8"
    UINT16 = "uint16"


class WorkingColorSpace(StrEnum):
    PROFILE_ENCODED = "profile-encoded"
    PROFILE_LINEAR_RGB = "profile-linear-rgb"


class ComputeKind(StrEnum):
    UINT8_PILLOW_LANCZOS = "uint8-pillow-lanczos"
    FLOAT32_PLANAR_LANCZOS = "float32-planar-lanczos"
    NEURAL = "neural"


class MasterEncoding(StrEnum):
    PNG_UINT8 = "png-uint8"
    PNG_UINT16 = "png-uint16"
    TIFF_UINT16 = "tiff-uint16"


class DeliveryLane(StrEnum):
    EIGHT_BIT_SAFE = "eight-bit-safe"
    NATIVE16_LOSSLESS = "native16-lossless"


class PrecisionPath(StrEnum):
    PRODUCTION_EIGHT_BIT = "production-eight-bit"
    EXPORT_NATIVE16 = "export-native16"
    LANCZOS_NATIVE16 = "lanczos-native16"


class ExecutionReadiness(StrEnum):
    ACTIVE = "active"
    CONTRACT_ONLY = "contract-only"
    REFUSED = "refused"


class PrecisionLayers(StrictModel):
    source_encoding: PixelEncoding
    working_space: WorkingColorSpace
    compute_kind: ComputeKind
    master_encoding: MasterEncoding
    delivery_lane: DeliveryLane


class PathCapability(StrictModel):
    path: PrecisionPath
    engine_ids: tuple[str, ...]
    family: str
    execution: ExecutionReadiness
    source_encodings: tuple[PixelEncoding, ...]
    working_spaces: tuple[WorkingColorSpace, ...]
    compute_kind: ComputeKind
    neural_dtypes: tuple[str, ...]
    master_encodings: tuple[MasterEncoding, ...]
    delivery_lane: DeliveryLane
    input_formats: tuple[str, ...]
    output_formats: tuple[str, ...]
    alpha: tuple[str, ...]
    max_pixels: int
    max_file_bytes: int | None = None
    notes: str


class PrecisionRequest(StrictModel):
    engine_id: str = Field(min_length=1, max_length=80)
    source_bit_depth: int = Field(ge=1, le=64)
    requested_dtype: str = Field(min_length=1, max_length=32)
    working_space: WorkingColorSpace = WorkingColorSpace.PROFILE_ENCODED
    path: PrecisionPath = PrecisionPath.PRODUCTION_EIGHT_BIT
    output_formats: tuple[str, ...] = ()


class PrecisionAdmission(StrictModel):
    schema_version: Literal[1] = 1
    document_type: Literal["precision-admission"] = "precision-admission"
    admitted: bool
    execution_readiness: ExecutionReadiness
    path: PrecisionPath
    engine_id: str
    requested_dtype: str
    layers: PrecisionLayers | None = None
    identity_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    reasons: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_status(self) -> PrecisionAdmission:
        if self.admitted:
            if self.layers is None or self.identity_sha256 is None:
                raise ValueError("an admitted precision path requires layers and identity")
            if self.execution_readiness is ExecutionReadiness.REFUSED:
                raise ValueError("an admitted path cannot be marked refused")
        elif self.execution_readiness is not ExecutionReadiness.REFUSED:
            raise ValueError("a refused admission must use execution_readiness=refused")
        elif self.layers is not None or self.identity_sha256 is not None:
            raise ValueError("a refused admission cannot claim precision identity")
        return self


EIGHT_BIT_PRODUCTION_LAYERS = PrecisionLayers(
    source_encoding=PixelEncoding.UINT8,
    working_space=WorkingColorSpace.PROFILE_ENCODED,
    compute_kind=ComputeKind.UINT8_PILLOW_LANCZOS,
    master_encoding=MasterEncoding.PNG_UINT8,
    delivery_lane=DeliveryLane.EIGHT_BIT_SAFE,
)

NATIVE16_LANCZOS_LAYERS = PrecisionLayers(
    source_encoding=PixelEncoding.UINT16,
    working_space=WorkingColorSpace.PROFILE_ENCODED,
    compute_kind=ComputeKind.FLOAT32_PLANAR_LANCZOS,
    master_encoding=MasterEncoding.PNG_UINT16,
    delivery_lane=DeliveryLane.NATIVE16_LOSSLESS,
)


def capability_matrix() -> tuple[PathCapability, ...]:
    """Declared capabilities. Neural dtypes are compute, not pixel encodings."""
    neural_8 = (
        PixelEncoding.UINT8,
    )
    return (
        PathCapability(
            path=PrecisionPath.PRODUCTION_EIGHT_BIT,
            engine_ids=("lanczos",),
            family="deterministic-resampler",
            execution=ExecutionReadiness.ACTIVE,
            source_encodings=neural_8,
            working_spaces=(WorkingColorSpace.PROFILE_ENCODED,),
            compute_kind=ComputeKind.UINT8_PILLOW_LANCZOS,
            neural_dtypes=("auto", "uint8"),
            master_encodings=(MasterEncoding.PNG_UINT8,),
            delivery_lane=DeliveryLane.EIGHT_BIT_SAFE,
            input_formats=("png", "jpeg", "webp", "tiff"),
            output_formats=("png", "jpeg", "webp", "tiff"),
            alpha=("none", "unassociated"),
            max_pixels=100_000_000,
            notes="Current run/batch/delivery path. 16-bit sources stay refused.",
        ),
        PathCapability(
            path=PrecisionPath.PRODUCTION_EIGHT_BIT,
            engine_ids=("mflux-seedvr2-3b", "mflux-seedvr2-7b"),
            family="diffusion-mlx",
            execution=ExecutionReadiness.ACTIVE,
            source_encodings=neural_8,
            working_spaces=(WorkingColorSpace.PROFILE_ENCODED,),
            compute_kind=ComputeKind.NEURAL,
            neural_dtypes=("auto", "fp16", "fp32", "bf16"),
            master_encodings=(MasterEncoding.PNG_UINT8,),
            delivery_lane=DeliveryLane.EIGHT_BIT_SAFE,
            input_formats=("png", "jpeg", "webp", "tiff"),
            output_formats=("png", "jpeg", "webp", "tiff"),
            alpha=("none", "unassociated"),
            max_pixels=100_000_000,
            notes="Neural dtype is load/inference precision, not native16 conservation.",
        ),
        PathCapability(
            path=PrecisionPath.PRODUCTION_EIGHT_BIT,
            engine_ids=("realplksr-spandrel", "realplksr-nomos-webphoto-4x"),
            family="convolutional-super-resolution",
            execution=ExecutionReadiness.ACTIVE,
            source_encodings=neural_8,
            working_spaces=(WorkingColorSpace.PROFILE_ENCODED,),
            compute_kind=ComputeKind.NEURAL,
            neural_dtypes=("auto", "fp16", "fp32", "bf16"),
            master_encodings=(MasterEncoding.PNG_UINT8,),
            delivery_lane=DeliveryLane.EIGHT_BIT_SAFE,
            input_formats=("png", "jpeg", "webp", "tiff"),
            output_formats=("png", "jpeg", "webp", "tiff"),
            alpha=("none", "unassociated"),
            max_pixels=100_000_000,
            notes="8-bit RGB execution. Do not read resolved dtype as pixel depth.",
        ),
        PathCapability(
            path=PrecisionPath.EXPORT_NATIVE16,
            engine_ids=("export-native16",),
            family="experimental-conversion",
            execution=ExecutionReadiness.ACTIVE,
            source_encodings=(PixelEncoding.UINT16,),
            working_spaces=(
                WorkingColorSpace.PROFILE_ENCODED,
                WorkingColorSpace.PROFILE_LINEAR_RGB,
            ),
            compute_kind=ComputeKind.FLOAT32_PLANAR_LANCZOS,
            neural_dtypes=(),
            master_encodings=(MasterEncoding.PNG_UINT16, MasterEncoding.TIFF_UINT16),
            delivery_lane=DeliveryLane.NATIVE16_LOSSLESS,
            input_formats=("png", "tiff"),
            output_formats=("png", "tiff"),
            alpha=("none", "unassociated", "associated-normalized"),
            max_pixels=MAX_NATIVE_PIXELS,
            max_file_bytes=NATIVE16_MAX_FILE_BYTES,
            notes="CLI conversion only; not a run, Library result or AI master.",
        ),
        PathCapability(
            path=PrecisionPath.LANCZOS_NATIVE16,
            engine_ids=("lanczos",),
            family="deterministic-resampler",
            execution=ExecutionReadiness.ACTIVE,
            source_encodings=(PixelEncoding.UINT16,),
            working_spaces=(
                WorkingColorSpace.PROFILE_ENCODED,
                WorkingColorSpace.PROFILE_LINEAR_RGB,
            ),
            compute_kind=ComputeKind.FLOAT32_PLANAR_LANCZOS,
            neural_dtypes=("auto", "uint8"),
            master_encodings=(MasterEncoding.PNG_UINT16, MasterEncoding.TIFF_UINT16),
            delivery_lane=DeliveryLane.NATIVE16_LOSSLESS,
            input_formats=("png", "tiff"),
            output_formats=("png", "tiff"),
            alpha=("none", "unassociated", "associated-normalized"),
            max_pixels=MAX_NATIVE_PIXELS,
            max_file_bytes=NATIVE16_MAX_FILE_BYTES,
            notes="Deterministic run path. RGB/RGBA masters only; JPEG/WebP remain refused.",
        ),
    )


class PixelPrecisionRecord(StrictModel):
    path: PrecisionPath
    source_encoding: PixelEncoding
    working_space: WorkingColorSpace
    compute_kind: ComputeKind
    master_encoding: MasterEncoding
    delivery_lane: DeliveryLane
    identity_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def verify_identity(self) -> PixelPrecisionRecord:
        expected = precision_identity_sha256(
            PrecisionLayers(
                source_encoding=self.source_encoding,
                working_space=self.working_space,
                compute_kind=self.compute_kind,
                master_encoding=self.master_encoding,
                delivery_lane=self.delivery_lane,
            )
        )
        if self.identity_sha256 != expected:
            raise ValueError("pixel precision identity does not match its layers")
        return self


def select_run_precision_path(engine_id: str, source_bit_depth: int) -> PrecisionPath:
    if source_bit_depth <= 8:
        return PrecisionPath.PRODUCTION_EIGHT_BIT
    if engine_id == "lanczos":
        return PrecisionPath.LANCZOS_NATIVE16
    return PrecisionPath.PRODUCTION_EIGHT_BIT


def pixel_precision_from_admission(admission: PrecisionAdmission) -> PixelPrecisionRecord:
    if not admission.admitted or admission.layers is None or admission.identity_sha256 is None:
        raise ValueError("refused precision admission has no pixel-precision record")
    return PixelPrecisionRecord(
        path=admission.path,
        source_encoding=admission.layers.source_encoding,
        working_space=admission.layers.working_space,
        compute_kind=admission.layers.compute_kind,
        master_encoding=admission.layers.master_encoding,
        delivery_lane=admission.layers.delivery_lane,
        identity_sha256=admission.identity_sha256,
    )


def legacy_eight_bit_pixel_precision(model_id: str) -> dict[str, str]:
    compute = (
        ComputeKind.UINT8_PILLOW_LANCZOS
        if model_id == "lanczos"
        else ComputeKind.NEURAL
    )
    layers = PrecisionLayers(
        source_encoding=PixelEncoding.UINT8,
        working_space=WorkingColorSpace.PROFILE_ENCODED,
        compute_kind=compute,
        master_encoding=MasterEncoding.PNG_UINT8,
        delivery_lane=DeliveryLane.EIGHT_BIT_SAFE,
    )
    return {
        "path": PrecisionPath.PRODUCTION_EIGHT_BIT.value,
        "source_encoding": layers.source_encoding.value,
        "working_space": layers.working_space.value,
        "compute_kind": layers.compute_kind.value,
        "master_encoding": layers.master_encoding.value,
        "delivery_lane": layers.delivery_lane.value,
        "identity_sha256": precision_identity_sha256(layers),
    }


def precision_identity_sha256(layers: PrecisionLayers) -> str:
    return _canonical_sha256(layers.model_dump(mode="json"))


def execution_identity_sha256(
    *,
    recipe_hash: str,
    requested_dtype: str,
    layers: PrecisionLayers,
) -> str:
    """Cache/recipe collision key. Neural dtype never stands in for pixel layers."""
    return _canonical_sha256(
        {
            "recipe_hash": recipe_hash,
            "requested_dtype": requested_dtype,
            "precision_identity_sha256": precision_identity_sha256(layers),
        }
    )


def historical_run_pixel_encoding(payload: Mapping[str, Any]) -> PixelEncoding:
    """Old runs stay 8-bit pixels even when neural dtype is fp16/bf16/uint8.

    Native16 claims need a versioned field. Extra keys are already forbidden
    by RunRecord; this helper also rejects smuggled pixel-encoding aliases.
    """
    request = payload.get("request")
    request_map = request if isinstance(request, Mapping) else {}
    for key in ("pixel_encoding", "native16", "source_encoding", "master_encoding"):
        if key in payload or key in request_map:
            raise ValueError(
                f"run claims {key!r}; current run schema has no native16 pixel field"
            )
    precision = payload.get("pixel_precision")
    if isinstance(precision, Mapping):
        source = str(precision.get("source_encoding") or "")
        master = str(precision.get("master_encoding") or "")
        if source == PixelEncoding.UINT16.value or master in {
            MasterEncoding.PNG_UINT16.value,
            MasterEncoding.TIFF_UINT16.value,
        }:
            return PixelEncoding.UINT16
        if source == PixelEncoding.UINT8.value or master == MasterEncoding.PNG_UINT8.value:
            return PixelEncoding.UINT8
        raise ValueError("pixel_precision does not declare a recognised pixel encoding")
    dtype = str(request_map.get("actual_dtype") or request_map.get("dtype") or "")
    if dtype.lower() in PIXEL_DTYPE_ALIASES:
        raise ValueError("neural dtype is not a native16 pixel-encoding proof")
    return PixelEncoding.UINT8


def admit_precision(
    request: PrecisionRequest,
    *,
    icc_profile: bytes | None = None,
    destination: Path | None = None,
) -> PrecisionAdmission:
    """Admit or refuse a path without creating output or mutating the source."""
    before = _destination_snapshot(destination)
    try:
        admission = _admit(request, icc_profile=icc_profile)
    except Exception:
        _assert_destination_unchanged(destination, before)
        raise
    _assert_destination_unchanged(destination, before)
    return admission


def _admit(request: PrecisionRequest, *, icc_profile: bytes | None) -> PrecisionAdmission:
    reasons: list[str] = []
    dtype = request.requested_dtype.strip().lower()
    if dtype in PIXEL_DTYPE_ALIASES:
        reasons.append(
            "requested dtype is a pixel-encoding alias; neural dtype cannot select native16"
        )
    source = _source_encoding(request.source_bit_depth, reasons)
    capability = _capability_for(request.engine_id, request.path)
    if capability is None:
        reasons.append(
            f"engine {request.engine_id!r} has no declared {request.path.value} precision path"
        )
        return _refused(request, reasons)
    if source is not None and source not in capability.source_encodings:
        reasons.append(
            f"{source.value} sources are not admitted on {request.path.value} for "
            f"{request.engine_id}"
        )
    if request.working_space not in capability.working_spaces:
        reasons.append(
            f"working space {request.working_space.value} is not admitted on {request.path.value}"
        )
    if dtype not in PIXEL_DTYPE_ALIASES and capability.neural_dtypes:
        if dtype not in capability.neural_dtypes:
            reasons.append(
                f"dtype {request.requested_dtype!r} is not declared for {request.engine_id}"
            )
    elif dtype not in PIXEL_DTYPE_ALIASES and capability.neural_dtypes == () and dtype != "auto":
        reasons.append(f"{request.path.value} does not take a neural dtype")
    format_reasons = _format_reasons(request.output_formats, capability)
    reasons.extend(format_reasons)
    if request.working_space is WorkingColorSpace.PROFILE_LINEAR_RGB:
        try:
            parse_linear_rgb_profile(icc_profile)
        except ValueError as exc:
            reasons.append(str(exc))
    if reasons:
        return _refused(request, reasons)
    layers = PrecisionLayers(
        source_encoding=source or PixelEncoding.UINT8,
        working_space=request.working_space,
        compute_kind=capability.compute_kind,
        master_encoding=capability.master_encodings[0],
        delivery_lane=capability.delivery_lane,
    )
    if capability.execution is ExecutionReadiness.CONTRACT_ONLY:
        reasons.append(
            "lanczos-native16 is contracted but not yet wired to production execution"
        )
    else:
        reasons.append(f"{request.path.value} is admitted for {request.engine_id}")
    return PrecisionAdmission(
        admitted=True,
        execution_readiness=capability.execution,
        path=request.path,
        engine_id=request.engine_id,
        requested_dtype=request.requested_dtype,
        layers=layers,
        identity_sha256=precision_identity_sha256(layers),
        reasons=reasons,
    )


def _source_encoding(bit_depth: int, reasons: list[str]) -> PixelEncoding | None:
    if bit_depth <= 8:
        return PixelEncoding.UINT8
    if bit_depth == 16:
        return PixelEncoding.UINT16
    reasons.append(f"source bit depth {bit_depth} is outside the uint8/uint16 contract")
    return None


def _capability_for(engine_id: str, path: PrecisionPath) -> PathCapability | None:
    for item in capability_matrix():
        if item.path is path and engine_id in item.engine_ids:
            return item
    if path is PrecisionPath.PRODUCTION_EIGHT_BIT:
        return PathCapability(
            path=PrecisionPath.PRODUCTION_EIGHT_BIT,
            engine_ids=(engine_id,),
            family="undeclared-eight-bit",
            execution=ExecutionReadiness.ACTIVE,
            source_encodings=(PixelEncoding.UINT8,),
            working_spaces=(WorkingColorSpace.PROFILE_ENCODED,),
            compute_kind=ComputeKind.NEURAL,
            neural_dtypes=("auto", "uint8", "fp16", "fp32", "bf16"),
            master_encodings=(MasterEncoding.PNG_UINT8,),
            delivery_lane=DeliveryLane.EIGHT_BIT_SAFE,
            input_formats=("png", "jpeg", "webp", "tiff"),
            output_formats=("png", "jpeg", "webp", "tiff"),
            alpha=("none", "unassociated"),
            max_pixels=100_000_000,
            notes="Undeclared local/test engines stay on the 8-bit production path.",
        )
    return None


def _format_reasons(formats: tuple[str, ...], capability: PathCapability) -> list[str]:
    reasons: list[str] = []
    for raw in formats:
        name = raw.strip().lower().lstrip(".")
        if name in {"jpg"}:
            name = "jpeg"
        if name in {"tif"}:
            name = "tiff"
        if name not in capability.output_formats:
            reasons.append(f"output format {raw!r} is not admitted on {capability.path.value}")
        if (
            capability.delivery_lane is DeliveryLane.NATIVE16_LOSSLESS
            and name in LOSSY_DELIVERY_FORMATS
        ):
            reasons.append("native16 delivery refuses JPEG/WebP until a quantisation policy exists")
    return reasons


def _refused(request: PrecisionRequest, reasons: list[str]) -> PrecisionAdmission:
    return PrecisionAdmission(
        admitted=False,
        execution_readiness=ExecutionReadiness.REFUSED,
        path=request.path,
        engine_id=request.engine_id,
        requested_dtype=request.requested_dtype,
        reasons=reasons,
    )


def _canonical_sha256(value: object) -> str:
    encoded = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _destination_snapshot(destination: Path | None) -> tuple[bool, bool]:
    if destination is None:
        return (False, False)
    return (destination.exists(), destination.parent.exists())


def _assert_destination_unchanged(
    destination: Path | None, before: tuple[bool, bool]
) -> None:
    if destination is None:
        return
    if _destination_snapshot(destination) != before:
        raise RuntimeError("precision admission must not create or mutate destination files")
