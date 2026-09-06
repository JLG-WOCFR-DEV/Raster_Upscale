from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image
from pydantic import ValidationError

from raster_upscale.color.icc import ToneCurve, build_matrix_profile
from raster_upscale.contracts.precision import (
    EIGHT_BIT_PRODUCTION_LAYERS,
    NATIVE16_LANCZOS_LAYERS,
    ComputeKind,
    DeliveryLane,
    ExecutionReadiness,
    PixelEncoding,
    PrecisionPath,
    PrecisionRequest,
    WorkingColorSpace,
    admit_precision,
    capability_matrix,
    execution_identity_sha256,
    historical_run_pixel_encoding,
    precision_identity_sha256,
)
from raster_upscale.image.png16 import write_png16
from raster_upscale.manifests.repository import ManifestRepository
from raster_upscale.planning import build_run_plan
from raster_upscale.recipes.repository import resolve_recipe
from raster_upscale.recipes.schema import RecipeDomain, UpscaleIntent, recipe_sha256
from raster_upscale.runs.schema import RunRecord

_FIXTURES = Path(__file__).parent / "fixtures"


def _eight_bit_png(path: Path) -> Path:
    Image.fromarray(np.zeros((8, 12, 3), dtype=np.uint8), mode="RGB").save(path)
    return path


def _sixteen_bit_png(path: Path) -> Path:
    write_png16(path, np.full((4, 6, 3), 258, dtype=np.uint16))
    return path


def _device_link_profile() -> bytes:
    data = bytearray(
        build_matrix_profile(
            description="link",
            primaries=((0.64, 0.33), (0.30, 0.60), (0.15, 0.06)),
            white_xyz=(0.95047, 1.0, 1.08883),
            curve=ToneCurve(kind="gamma", gamma=2.0),
        )
    )
    data[12:16] = b"link"
    return bytes(data)


def test_eight_bit_production_lanczos_is_admitted_and_active() -> None:
    admission = admit_precision(
        PrecisionRequest(
            engine_id="lanczos",
            source_bit_depth=8,
            requested_dtype="uint8",
        )
    )
    assert admission.admitted is True
    assert admission.execution_readiness is ExecutionReadiness.ACTIVE
    assert admission.layers == EIGHT_BIT_PRODUCTION_LAYERS
    assert admission.identity_sha256 == precision_identity_sha256(EIGHT_BIT_PRODUCTION_LAYERS)


def test_native16_worker_is_refused_before_any_output(tmp_path: Path) -> None:
    source = _sixteen_bit_png(tmp_path / "source.png")
    destination = tmp_path / "new-parent" / "output.png"
    before = source.read_bytes()
    admission = admit_precision(
        PrecisionRequest(
            engine_id="mflux-seedvr2-3b",
            source_bit_depth=16,
            requested_dtype="fp16",
        ),
        destination=destination,
    )
    assert admission.admitted is False
    assert admission.execution_readiness is ExecutionReadiness.REFUSED
    assert "uint16 sources are not admitted" in " ".join(admission.reasons)
    assert not destination.exists()
    assert not destination.parent.exists()
    assert source.read_bytes() == before

    output_root = tmp_path / "runs"
    plan = build_run_plan(
        model_id="mflux-seedvr2-3b",
        source_path=source,
        output_root=output_root,
        scale=2.0,
        target_width=None,
        target_height=None,
        device="mlx",
        dtype="fp16",
        seed=0,
        parameters={},
        model_path=None,
        reference_path=None,
    )
    assert plan.can_execute is False
    assert any(
        check.code == "input.bit_depth" and check.status == "failed" for check in plan.checks
    )
    assert any(check.code == "precision.path" and check.status == "failed" for check in plan.checks)
    assert not output_root.exists()
    assert source.read_bytes() == before


@pytest.mark.parametrize("dtype_alias", ["uint16", "native16", "png16", "tiff16"])
def test_pixel_dtype_alias_cannot_select_native16(dtype_alias: str) -> None:
    admission = admit_precision(
        PrecisionRequest(
            engine_id="lanczos",
            source_bit_depth=8,
            requested_dtype=dtype_alias,
        )
    )
    assert admission.admitted is False
    assert "pixel-encoding alias" in " ".join(admission.reasons)


def test_unsupported_linear_profiles_are_refused_without_output(tmp_path: Path) -> None:
    destination = tmp_path / "out" / "master.png"
    missing = admit_precision(
        PrecisionRequest(
            engine_id="lanczos",
            source_bit_depth=16,
            requested_dtype="uint8",
            working_space=WorkingColorSpace.PROFILE_LINEAR_RGB,
            path=PrecisionPath.LANCZOS_NATIVE16,
        ),
        destination=destination,
    )
    assert missing.admitted is False
    assert "embedded RGB profile" in " ".join(missing.reasons)
    assert not destination.exists()

    linked = admit_precision(
        PrecisionRequest(
            engine_id="export-native16",
            source_bit_depth=16,
            requested_dtype="auto",
            working_space=WorkingColorSpace.PROFILE_LINEAR_RGB,
            path=PrecisionPath.EXPORT_NATIVE16,
        ),
        icc_profile=_device_link_profile(),
        destination=destination,
    )
    assert linked.admitted is False
    assert "display/input matrix profiles" in " ".join(linked.reasons)
    assert not destination.exists()


def test_native16_jpeg_and_webp_are_refused() -> None:
    admission = admit_precision(
        PrecisionRequest(
            engine_id="lanczos",
            source_bit_depth=16,
            requested_dtype="uint8",
            path=PrecisionPath.LANCZOS_NATIVE16,
            output_formats=("jpeg", "webp"),
        )
    )
    assert admission.admitted is False
    joined = " ".join(admission.reasons)
    assert "JPEG/WebP" in joined or "jpeg" in joined


def test_lanczos_native16_is_admitted_and_executable() -> None:
    admission = admit_precision(
        PrecisionRequest(
            engine_id="lanczos",
            source_bit_depth=16,
            requested_dtype="uint8",
            path=PrecisionPath.LANCZOS_NATIVE16,
        )
    )
    assert admission.admitted is True
    assert admission.execution_readiness is ExecutionReadiness.ACTIVE
    assert admission.layers is not None
    assert admission.layers.compute_kind is ComputeKind.FLOAT32_PLANAR_LANCZOS
    assert admission.layers.delivery_lane is DeliveryLane.NATIVE16_LOSSLESS


def test_precision_variants_do_not_share_recipe_or_cache_identity() -> None:
    recipe = resolve_recipe(
        model_id="lanczos",
        intent=UpscaleIntent.FAITHFUL,
        domain=RecipeDomain.ARCHIVE,
        parameters={},
    )
    material = recipe.model_dump(mode="json", exclude={"recipe_hash"})
    assert recipe.recipe_hash == recipe_sha256(material)

    eight = execution_identity_sha256(
        recipe_hash=recipe.recipe_hash,
        requested_dtype="uint8",
        layers=EIGHT_BIT_PRODUCTION_LAYERS,
    )
    native = execution_identity_sha256(
        recipe_hash=recipe.recipe_hash,
        requested_dtype="uint8",
        layers=NATIVE16_LANCZOS_LAYERS,
    )
    fp16 = execution_identity_sha256(
        recipe_hash=recipe.recipe_hash,
        requested_dtype="fp16",
        layers=EIGHT_BIT_PRODUCTION_LAYERS,
    )
    assert eight != native
    assert eight != fp16
    assert precision_identity_sha256(EIGHT_BIT_PRODUCTION_LAYERS) != precision_identity_sha256(
        NATIVE16_LANCZOS_LAYERS
    )
    assert precision_identity_sha256(EIGHT_BIT_PRODUCTION_LAYERS) == precision_identity_sha256(
        EIGHT_BIT_PRODUCTION_LAYERS
    )


def test_historical_eight_bit_runs_remain_readable() -> None:
    for fixture in (
        _FIXTURES / "schema-v1" / "run.json",
        _FIXTURES / "schema-v5" / "run.json",
    ):
        original = fixture.read_bytes()
        run = RunRecord.model_validate_json(original)
        payload = json.loads(original)
        assert historical_run_pixel_encoding(payload) is PixelEncoding.UINT8
        assert historical_run_pixel_encoding(run.model_dump(mode="json")) is PixelEncoding.UINT8
        assert run.request.dtype in {"uint8", "bf16", "fp16", "fp32", "auto"}
        assert fixture.read_bytes() == original


def test_run_schema_rejects_smuggled_native16_pixel_fields() -> None:
    payload = json.loads((_FIXTURES / "schema-v5" / "run.json").read_text(encoding="utf-8"))
    current = RunRecord.model_validate(payload).model_dump(mode="json")
    current["pixel_encoding"] = "uint16"
    with pytest.raises(ValidationError):
        RunRecord.model_validate(current)
    with pytest.raises(ValueError, match="native16 pixel field"):
        historical_run_pixel_encoding(current)


def test_native16_lanczos_preflight_can_execute_without_creating_output(tmp_path: Path) -> None:
    source = _sixteen_bit_png(tmp_path / "source.png")
    output_root = tmp_path / "runs"
    plan = build_run_plan(
        model_id="lanczos",
        source_path=source,
        output_root=output_root,
        scale=2.0,
        target_width=None,
        target_height=None,
        device="cpu",
        dtype="uint8",
        seed=0,
        parameters={},
        model_path=None,
        reference_path=None,
    )
    assert plan.can_execute is True
    assert any(
        check.code == "input.bit_depth" and check.status == "passed" for check in plan.checks
    )
    assert any(
        check.code == "precision.path" and check.status == "passed" for check in plan.checks
    )
    assert not output_root.exists()
    assert source.read_bytes() == (tmp_path / "source.png").read_bytes()


def test_production_preflight_still_executes_eight_bit_lanczos(tmp_path: Path) -> None:
    source = _eight_bit_png(tmp_path / "eight.png")
    output_root = tmp_path / "runs"
    plan = build_run_plan(
        model_id="lanczos",
        source_path=source,
        output_root=output_root,
        scale=2.0,
        target_width=None,
        target_height=None,
        device="cpu",
        dtype="uint8",
        seed=0,
        parameters={},
        model_path=None,
        reference_path=None,
    )
    assert plan.can_execute is True
    assert any(
        check.code == "precision.path" and check.status == "passed" for check in plan.checks
    )
    assert not output_root.exists()


def test_capability_matrix_matches_manifest_dtypes() -> None:
    repository = ManifestRepository()
    seen_paths = {item.path for item in capability_matrix()}
    assert seen_paths == set(PrecisionPath)
    for capability in capability_matrix():
        if capability.path is PrecisionPath.EXPORT_NATIVE16:
            continue
        for engine_id in capability.engine_ids:
            declared = {
                dtype
                for provider in repository.get(engine_id).runtime.providers
                for dtype in provider.dtypes
            }
            assert declared <= set(capability.neural_dtypes)
            assert "auto" in capability.neural_dtypes
        if capability.path is PrecisionPath.PRODUCTION_EIGHT_BIT:
            assert PixelEncoding.UINT16 not in capability.source_encodings
            assert capability.delivery_lane is DeliveryLane.EIGHT_BIT_SAFE
        if capability.compute_kind is ComputeKind.NEURAL:
            assert "uint16" not in capability.neural_dtypes
            assert "native16" not in capability.neural_dtypes
