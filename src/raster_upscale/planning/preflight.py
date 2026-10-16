from __future__ import annotations

import hashlib
import json
import math
import shutil
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from raster_upscale.adapters.base import RuntimeContext
from raster_upscale.adapters.registry import AdapterRegistry
from raster_upscale.batch.geometry import (
    BatchGeometryRequest,
    GeometryMode,
    ResolvedBatchGeometry,
    resolve_batch_geometry,
)
from raster_upscale.batch.identity import assign_item_ids
from raster_upscale.batch.inputs import (
    ResolvedBatchInput,
    output_relative_path,
    resolve_batch_inputs,
)
from raster_upscale.batch.naming import portable_name_key
from raster_upscale.batch.schema import DeliveryFormat, DeliverySpec
from raster_upscale.benchmark.schema import BenchmarkSessionRecord
from raster_upscale.campaign.io import load_campaign, resolve_campaign_path
from raster_upscale.campaign.judge_runner import KNOWN_JUDGES
from raster_upscale.conflicts import ConflictPolicy, resolve_destination
from raster_upscale.contracts.precision import (
    ExecutionReadiness,
    PrecisionPath,
    PrecisionRequest,
    admit_precision,
    select_run_precision_path,
)
from raster_upscale.corpus.repository import load_corpus, validate_corpus_files
from raster_upscale.debug.judge_readiness import probe_judge_readiness
from raster_upscale.image.gainmap import GainMapObservation
from raster_upscale.image.geometry import resolve_target_geometry
from raster_upscale.image.io import inspect_image, sha256_file
from raster_upscale.manifests.parameters import resolve_parameters
from raster_upscale.manifests.repository import ManifestRepository
from raster_upscale.models.cache import AssetState, ModelAssetStore
from raster_upscale.recipes.repository import resolve_recipe
from raster_upscale.recipes.schema import UpscaleRecipe
from raster_upscale.runs.orchestrator import _resolve_model_path


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CheckStatus(StrEnum):
    PASSED = "passed"
    WARNING = "warning"
    FAILED = "failed"


class PreflightCheck(StrictModel):
    code: str
    status: CheckStatus
    detail: str
    data: dict[str, Any] = Field(default_factory=dict)


class PreflightPlan(StrictModel):
    schema_version: Literal[1] = 1
    command: Literal[
        "run",
        "benchmark.run",
        "campaign.run",
        "campaign.judge",
        "judge.run",
        "batch.run",
    ]
    plan_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    intent: dict[str, Any]
    checks: list[PreflightCheck]
    can_execute: bool
    estimated_output_bytes: int = Field(ge=0)


def build_run_plan(
    *,
    model_id: str,
    source_path: Path,
    output_root: Path,
    scale: float | None,
    target_width: int | None,
    target_height: int | None,
    device: str,
    dtype: str,
    seed: int | None,
    parameters: dict[str, Any],
    model_path: Path | None,
    reference_path: Path | None,
) -> PreflightPlan:
    source = source_path.expanduser().resolve()
    if not source.is_file():
        raise ValueError(f"Input image does not exist: {source}")
    source_info = inspect_image(source)
    geometry = resolve_target_geometry(
        source_info.width,
        source_info.height,
        scale=scale,
        target_width=target_width,
        target_height=target_height,
    )
    manifest = ManifestRepository().get(model_id)
    resolved_parameters = resolve_parameters(manifest, parameters)
    checks = _model_checks(
        manifest=manifest,
        model_path=model_path,
        output_root=output_root,
        device=device,
        dtype=dtype,
    )
    checks.append(_run_bit_depth_check(model_id, [("input", source_info.bit_depth)]))
    checks.append(
        _precision_path_check(
            engine_id=model_id,
            source_bit_depth=source_info.bit_depth,
            dtype=dtype,
        )
    )
    reference = reference_path.expanduser().resolve() if reference_path else None
    if reference is not None and not reference.is_file():
        raise ValueError(f"Reference image does not exist: {reference}")
    if reference is not None:
        source_depth = 8 if source_info.bit_depth is None else source_info.bit_depth
        if select_run_precision_path(model_id, source_depth) is PrecisionPath.LANCZOS_NATIVE16:
            checks.append(
                PreflightCheck(
                    code="input.reference",
                    status=CheckStatus.FAILED,
                    detail="native16 Lanczos runs do not accept a reference image",
                )
            )
        else:
            checks.append(_bit_depth_check([("reference", inspect_image(reference).bit_depth)]))
    estimated = geometry.target_width * geometry.target_height * 4 * 3
    checks.append(_disk_check(output_root, estimated))
    checks.append(_output_root_check(output_root))
    model_asset = _check_data(checks, "model.asset")
    intent = {
        "command": "run",
        "model_id": model_id,
        "model_manifest_sha256": _manifest_fingerprint(manifest),
        "model_asset": model_asset,
        "input": {"path": str(source), "sha256": sha256_file(source)},
        "reference": (
            {"path": str(reference), "sha256": sha256_file(reference)} if reference else None
        ),
        "output_root": str(output_root.expanduser().resolve()),
        "geometry": {
            "source_width": geometry.source_width,
            "source_height": geometry.source_height,
            "target_width": geometry.target_width,
            "target_height": geometry.target_height,
        },
        "device": device,
        "dtype": dtype,
        "seed": seed,
        "parameters": resolved_parameters,
        "model_path": str(model_path.expanduser().resolve()) if model_path else None,
        "protocol_versions": _protocol_versions(manifest),
    }
    return _plan("run", intent, checks, estimated)


def build_batch_plan(
    *,
    input_specifications: list[str],
    model_id: str,
    output_root: Path,
    output_directory: Path,
    geometry_request: BatchGeometryRequest,
    device: str,
    dtype: str,
    seed: int | None,
    parameters: dict[str, Any],
    model_path: Path | None,
    preserve_tree: bool,
    name_suffix: str,
    conflict_policy: ConflictPolicy,
    continue_on_error: bool,
    delivery_spec: DeliverySpec,
    recipe: UpscaleRecipe,
    frozen_items: list[dict[str, Any]] | None = None,
    name_template: str | None = None,
) -> PreflightPlan:
    if (
        geometry_request.mode is GeometryMode.PHYSICAL
        and delivery_spec.format is DeliveryFormat.WEBP
    ):
        raise ValueError("Physical sizing requires PNG, JPEG, or TIFF delivery with PPI metadata")
    if delivery_spec.bit_depth == 16 and geometry_request.mode is GeometryMode.PHYSICAL:
        raise ValueError("native16 delivery refuses physical PPI metadata")
    inputs = resolve_batch_inputs(
        input_specifications,
        preserve_tree=preserve_tree,
    )
    if delivery_spec.alpha_policy == "reject":
        alpha_sources = [str(item.source) for item in inputs if item.has_alpha]
        if alpha_sources:
            raise ValueError(
                "JPEG delivery rejects alpha; choose PNG, WebP, or TIFF for: "
                + ", ".join(alpha_sources)
            )
    evidence_root = output_root.expanduser().resolve()
    delivery_root = output_directory.expanduser().resolve()
    if delivery_root.is_symlink():
        raise ValueError(f"Batch output directory cannot be a symbolic link: {delivery_root}")
    manifest = ManifestRepository().get(model_id)
    resolved_parameters = resolve_parameters(manifest, parameters)
    if recipe.model_id != model_id or recipe.parameters != resolved_parameters:
        raise ValueError("resolved recipe does not match the selected model and parameters")
    if recipe.model_manifest_sha256 != _manifest_fingerprint(manifest):
        raise ValueError("resolved recipe manifest hash differs from the selected model")
    expected_recipe = resolve_recipe(
        model_id=model_id,
        intent=recipe.intent,
        domain=recipe.domain,
        parameters=resolved_parameters,
    )
    if recipe != expected_recipe:
        raise ValueError("imported recipe differs from the canonical local resolver")
    checks = list(
        _model_checks(
            manifest=manifest,
            model_path=model_path,
            output_root=evidence_root,
            device=device,
            dtype=dtype,
        )
    )
    checks.extend(
        [
            PreflightCheck(
                code="batch.inputs",
                status=CheckStatus.PASSED,
                detail=f"{len(inputs)} unique images resolved in deterministic order",
            ),
            PreflightCheck(
                code="batch.geometry",
                status=CheckStatus.PASSED,
                detail=f"exclusive geometry mode: {geometry_request.mode.value}",
                data=geometry_request.model_dump(mode="json", exclude_none=True),
            ),
            _output_root_check(evidence_root),
            _output_root_check(delivery_root),
        ]
    )
    planned_items: list[dict[str, Any]] = []
    destinations: set[str] = set()
    estimated = 0
    frozen_by_source = {str(item.get("source_path")): dict(item) for item in (frozen_items or [])}
    if frozen_items is not None and len(frozen_by_source) != len(inputs):
        raise ValueError("resume batch inputs differ from the frozen item set")
    assigned_ids = assign_item_ids([str(item.source) for item in inputs])
    for index, item in enumerate(inputs, start=1):
        frozen = frozen_by_source.get(str(item.source)) if frozen_items is not None else None
        if frozen_items is not None and frozen is None:
            raise ValueError(f"resume batch contains a different source: {item.source}")
        item_id = str(frozen["item_id"]) if frozen is not None else assigned_ids[str(item.source)]
        geometry = resolve_batch_geometry(
            geometry_request,
            source_width=item.width,
            source_height=item.height,
        )
        _validate_model_geometry(manifest, geometry)
        target_width = geometry.target_width
        target_height = geometry.target_height
        relative_output = output_relative_path(
            item, name_suffix=name_suffix, extension=delivery_spec.extension,
            name_template=name_template, target_width=target_width,
            target_height=target_height, index=index,
        )
        if frozen is not None:
            if _resume_source_identity_changed(frozen, item):
                raise ValueError(f"resume batch item changed: {item.source}")
            if _frozen_matches_envelope_output(
                frozen,
                relative_output=relative_output.as_posix(),
                target_width=target_width,
                target_height=target_height,
                geometry=geometry,
            ):
                destination = Path(str(frozen["destination"]))
                conflict_action = str(frozen["conflict_action"])
                if conflict_action not in {"use", "skip", "rename", "overwrite"}:
                    raise ValueError(f"invalid frozen conflict action: {conflict_action}")
            else:
                # Item overlays may rewrite destination/geometry after the envelope
                # plan is hashed. Resume must keep the envelope paths in the plan.
                destination = delivery_root.joinpath(*relative_output.parts).expanduser().absolute()
                conflict_action = "use"
        else:
            requested_destination = delivery_root.joinpath(*relative_output.parts)
            resolution = resolve_destination(
                requested_destination,
                policy=conflict_policy,
            )
            destination = resolution.destination
            conflict_action = resolution.action.value
        try:
            destination.absolute().relative_to(delivery_root.absolute())
        except ValueError as exc:
            raise ValueError(f"Batch destination escapes output directory: {destination}") from exc
        destination_key = portable_name_key(str(destination))
        if destination_key in destinations:
            raise ValueError(f"Batch destination collision: {destination}")
        destinations.add(destination_key)
        bytes_per_pixel = 8 if delivery_spec.bit_depth == 16 else 4
        estimated += target_width * target_height * bytes_per_pixel * 3
        planned_items.append(
            {
                "item_id": item_id,
                "source_path": str(item.source),
                "source_sha256": item.source_sha256,
                "source_width": item.width,
                "source_height": item.height,
                "source_encoded_width": item.encoded_width,
                "source_encoded_height": item.encoded_height,
                "source_has_alpha": item.has_alpha,
                "source_bit_depth": item.bit_depth,
                "source_exif_present": item.exif_present,
                "source_orientation": item.exif_orientation,
                "source_gps_present": item.gps_present,
                "source_thumbnail_present": item.thumbnail_present,
                "source_icc_profile_sha256": item.icc_profile_sha256,
                "source_gain_map": item.gain_map.model_dump(mode="json"),
                "target_width": target_width,
                "target_height": target_height,
                "geometry": geometry.model_dump(mode="json"),
                "relative_output": relative_output.as_posix(),
                "destination": str(destination),
                "conflict_action": conflict_action,
            }
        )
    depth_entries = [(planned["item_id"], planned["source_bit_depth"]) for planned in planned_items]
    if _admits_single_lanczos_native16(
        model_id=model_id, inputs=inputs, delivery_spec=delivery_spec
    ):
        checks.append(_run_bit_depth_check(model_id, depth_entries))
    else:
        checks.append(_bit_depth_check(depth_entries))
        if delivery_spec.bit_depth == 16:
            checks.append(
                PreflightCheck(
                    code="delivery.bit_depth",
                    status=CheckStatus.FAILED,
                    detail=(
                        "native16 batch delivery admits one Lanczos PNG/TIFF item "
                        "from a 16-bit source"
                    ),
                    data={"limit": 16, "item_count": len(inputs), "model_id": model_id},
                )
            )
    checks.append(
        _precision_path_check(
            engine_id=model_id,
            source_bit_depth=max(
                (item.bit_depth for item in inputs if item.bit_depth is not None),
                default=8,
            ),
            dtype=dtype,
        )
    )
    checks.append(
        _gain_map_check(
            [
                (planned["item_id"], item.gain_map)
                for planned, item in zip(planned_items, inputs, strict=True)
            ]
        )
    )
    checks.append(_disk_check(evidence_root, estimated))
    checks.append(_disk_check(delivery_root, estimated // 3))
    model_asset = _check_data(checks, "model.asset")
    intent = {
        "command": "batch.run",
        "inputs": planned_items,
        "model_id": model_id,
        "model_manifest_sha256": _manifest_fingerprint(manifest),
        "model_asset": model_asset,
        "output_root": str(evidence_root),
        "output_directory": str(delivery_root),
        "scale": (
            geometry_request.scale
            if geometry_request.mode is GeometryMode.SCALE
            else None
        ),
        "geometry_request": geometry_request.model_dump(mode="json"),
        "device": device,
        "dtype": dtype,
        "seed": seed,
        "parameters": resolved_parameters,
        "model_path": str(model_path.expanduser().resolve()) if model_path else None,
        "preserve_tree": preserve_tree,
        "name_suffix": name_suffix,
        "name_template": name_template,
        "conflict_policy": conflict_policy.value,
        "continue_on_error": continue_on_error,
        "delivery": delivery_spec.model_dump(mode="json"),
        "recipe": recipe.model_dump(mode="json"),
        "pipeline": {
            "decode_capacity": 1,
            "inference_lanes": 1,
            "encode_capacity": 1,
            "backpressure": "sequential",
        },
        "protocol_versions": {
            **_protocol_versions(manifest),
            "batch_record": 7,
            "upscale_recipe": 1,
        },
    }
    return _plan("batch.run", intent, checks, estimated)


def build_benchmark_plan(
    *,
    corpus_manifest: Path,
    model_id: str,
    output_root: Path,
    device: str,
    dtype: str,
    seed: int | None,
    parameters: dict[str, Any],
    model_path: Path | None,
    families: list[str] | None,
    case_ids: list[str] | None,
    limit: int | None,
    continue_on_error: bool,
    require_qualified: bool = False,
) -> PreflightPlan:
    manifest_path = corpus_manifest.expanduser().resolve()
    corpus = load_corpus(manifest_path)
    corpus_errors = validate_corpus_files(manifest_path, corpus)
    checks = [
        PreflightCheck(
            code="corpus.integrity",
            status=CheckStatus.FAILED if corpus_errors else CheckStatus.PASSED,
            detail=(
                "; ".join(corpus_errors) if corpus_errors else f"{len(corpus.cases)} cases verified"
            ),
        )
    ]
    requested = set(case_ids or [])
    available = {case.id for case in corpus.cases}
    missing = sorted(requested - available)
    if missing:
        checks.append(
            PreflightCheck(
                code="corpus.selection",
                status=CheckStatus.FAILED,
                detail="Unknown corpus case ids: " + ", ".join(missing),
            )
        )
    selected = [
        case
        for case in corpus.cases
        if (not families or case.family in families) and (not requested or case.id in requested)
    ]
    if limit is not None:
        selected = selected[:limit]
    checks.append(
        PreflightCheck(
            code="corpus.selection",
            status=CheckStatus.PASSED if selected else CheckStatus.FAILED,
            detail=f"{len(selected)} cases selected" if selected else "No cases selected",
        )
    )
    manifest = ManifestRepository().get(model_id)
    resolved_parameters = resolve_parameters(manifest, parameters)
    checks.extend(
        _model_checks(
            manifest=manifest,
            model_path=model_path,
            output_root=output_root,
            device=device,
            dtype=dtype,
        )
    )
    estimated = sum(case.reference_width * case.reference_height * 4 * 3 for case in selected)
    checks.append(
        _bit_depth_check(
            [
                (case.id, inspect_image(case.resolve_input(manifest_path)).bit_depth)
                for case in selected
            ]
        )
    )
    checks.append(
        _precision_path_check(
            engine_id=model_id,
            source_bit_depth=max(
                (
                    inspect_image(case.resolve_input(manifest_path)).bit_depth or 8
                    for case in selected
                ),
                default=8,
            ),
            dtype=dtype,
        )
    )
    checks.append(_disk_check(output_root, estimated))
    checks.append(_output_root_check(output_root))
    model_asset = _check_data(checks, "model.asset")
    intent = {
        "command": "benchmark.run",
        "corpus": {"path": str(manifest_path), "sha256": sha256_file(manifest_path)},
        "model_id": model_id,
        "model_manifest_sha256": _manifest_fingerprint(manifest),
        "model_asset": model_asset,
        "output_root": str(output_root.expanduser().resolve()),
        "device": device,
        "dtype": dtype,
        "seed": seed,
        "parameters": resolved_parameters,
        "model_path": str(model_path.expanduser().resolve()) if model_path else None,
        "families": sorted(families or []),
        "case_ids": [case.id for case in selected],
        "limit": limit,
        "continue_on_error": continue_on_error,
        "require_qualified": require_qualified,
        "protocol_versions": _protocol_versions(manifest),
    }
    return _plan("benchmark.run", intent, checks, estimated)


def build_campaign_plan(
    campaign_path: Path,
    *,
    only: list[str] | None,
    skip_judges: bool,
    fail_fast: bool,
) -> PreflightPlan:
    path = campaign_path.expanduser().resolve()
    campaign = load_campaign(path)
    corpus = resolve_campaign_path(path, campaign.corpus)
    selected = campaign.benchmarks
    if only:
        selected = [benchmark for benchmark in selected if benchmark.id in set(only)]
        missing = sorted(set(only) - {benchmark.id for benchmark in selected})
        if missing:
            raise ValueError("Unknown benchmark ids: " + ", ".join(missing))
    checks: list[PreflightCheck] = []
    benchmark_hashes: dict[str, str] = {}
    benchmark_protocols: dict[str, dict[str, Any]] = {}
    estimated = 0
    for benchmark in selected:
        plan = build_benchmark_plan(
            corpus_manifest=corpus,
            model_id=benchmark.model,
            output_root=resolve_campaign_path(path, benchmark.output_root),
            device=benchmark.device,
            dtype=benchmark.dtype,
            seed=benchmark.seed,
            parameters=dict(benchmark.parameters),
            model_path=None,
            families=benchmark.families or None,
            case_ids=benchmark.case_ids or None,
            limit=benchmark.limit,
            continue_on_error=not fail_fast,
            require_qualified=False,
        )
        benchmark_hashes[benchmark.id] = plan.plan_hash
        benchmark_protocols[benchmark.id] = dict(plan.intent["protocol_versions"])
        estimated += plan.estimated_output_bytes
        checks.extend(
            check.model_copy(update={"code": f"benchmark.{benchmark.id}.{check.code}"})
            for check in plan.checks
        )
    if not skip_judges:
        checks.extend(_judge_checks(campaign.judges))
    intent = {
        "command": "campaign.run",
        "campaign": {"path": str(path), "sha256": sha256_file(path)},
        "only": sorted(only or []),
        "skip_judges": skip_judges,
        "fail_fast": fail_fast,
        "benchmark_plans": benchmark_hashes,
        "judges": [] if skip_judges else list(campaign.judges),
        "job_root": str(
            (
                resolve_campaign_path(path, campaign.evaluation_output) / campaign.id / "jobs"
            ).resolve()
        ),
        "protocol_versions": {
            "preflight_plan": 1,
            "job_journal": 1,
            "campaign_manifest": campaign.schema_version,
            "benchmarks": benchmark_protocols,
        },
    }
    return _plan("campaign.run", intent, checks, estimated)


def build_judge_plan(
    *,
    session_directories: list[Path],
    output_root: Path,
    judges: list[str],
) -> PreflightPlan:
    if not session_directories:
        raise ValueError("At least one session is required")
    if not judges:
        raise ValueError("At least one judge is required")
    _validate_judge_names(judges)
    sessions, checks = _session_identities(session_directories)
    checks.extend(_judge_checks(judges))
    estimated = max(16 * 1024 * 1024, len(sessions) * len(judges) * 1024 * 1024)
    checks.append(_disk_check(output_root, estimated))
    checks.append(_output_root_check(output_root))
    intent = {
        "command": "judge.run",
        "sessions": sessions,
        "output_root": str(output_root.expanduser().resolve()),
        "judges": list(judges),
        "protocol_versions": {
            "preflight_plan": 1,
            "job_journal": 1,
            "benchmark_session": 4,
            "judge_runner": 1,
        },
    }
    return _plan("judge.run", intent, checks, estimated)


def build_campaign_judge_plan(
    campaign_path: Path,
    *,
    judges: list[str] | None,
) -> PreflightPlan:
    path = campaign_path.expanduser().resolve()
    campaign = load_campaign(path)
    selected_judges = list(judges) if judges is not None else list(campaign.judges)
    for extra in ("matrix_slice", "summary"):
        if extra not in selected_judges:
            selected_judges.append(extra)
    _validate_judge_names(selected_judges)

    session_map: dict[str, str] = {}
    directories: list[Path] = []
    for benchmark in campaign.benchmarks:
        if benchmark.session_path:
            session = resolve_campaign_path(path, benchmark.session_path)
        else:
            root = resolve_campaign_path(path, benchmark.output_root)
            session = _latest_benchmark_session(root)
            if session is None:
                raise ValueError(f"No session for benchmark {benchmark.id!r} under {root}")
        session_map[benchmark.id] = str(session.resolve())
        directories.append(session)

    if not directories:
        raise ValueError("Campaign has no benchmarks/sessions to judge")

    sessions, checks = _session_identities(directories)
    checks.extend(_judge_checks(selected_judges))
    output_root = resolve_campaign_path(path, campaign.evaluation_output) / campaign.id
    estimated = max(
        16 * 1024 * 1024,
        len(sessions) * len(selected_judges) * 1024 * 1024,
    )
    checks.append(_disk_check(output_root, estimated))
    checks.append(_output_root_check(output_root))
    intent = {
        "command": "campaign.judge",
        "campaign": {"path": str(path), "sha256": sha256_file(path)},
        "sessions": sessions,
        "session_map": session_map,
        "output_root": str(output_root.resolve()),
        "job_root": str((output_root / "jobs").resolve()),
        "judges": selected_judges,
        "protocol_versions": {
            "preflight_plan": 1,
            "job_journal": 1,
            "campaign_manifest": campaign.schema_version,
            "benchmark_session": 4,
            "judge_runner": 1,
        },
    }
    return _plan("campaign.judge", intent, checks, estimated)


def _validate_model_geometry(manifest, geometry: ResolvedBatchGeometry) -> None:
    if manifest.model.arbitrary_target_size:
        return
    for native_scale in manifest.model.native_scales:
        if math.isclose(
            geometry.effective_scale_x,
            native_scale,
            rel_tol=1e-9,
            abs_tol=1e-9,
        ) and math.isclose(
            geometry.effective_scale_y,
            native_scale,
            rel_tol=1e-9,
            abs_tol=1e-9,
        ):
            return
    raise ValueError(
        f"Model {manifest.id!r} does not declare arbitrary target sizing; "
        f"{geometry.target_width}x{geometry.target_height} resolves to "
        f"{geometry.effective_scale_x:.6g}x{geometry.effective_scale_y:.6g}, "
        f"outside native scales {manifest.model.native_scales}"
    )


def _model_checks(*, manifest, model_path: Path | None, output_root: Path, device: str, dtype: str):
    checks: list[PreflightCheck] = []
    provider_candidates = (
        list(manifest.runtime.providers)
        if device == "auto"
        else [
            provider
            for provider in manifest.runtime.providers
            if provider.device.split(":", maxsplit=1)[0] == device.split(":", maxsplit=1)[0]
        ]
    )
    if device != "auto" and not provider_candidates:
        checks.append(
            PreflightCheck(
                code="runtime.device",
                status=CheckStatus.FAILED,
                detail=f"Device {device!r} is not declared by {manifest.id}",
            )
        )
    else:
        checks.append(PreflightCheck(code="runtime.device", status="passed", detail=device))
    if dtype != "auto" and not any(dtype in provider.dtypes for provider in provider_candidates):
        checks.append(
            PreflightCheck(
                code="runtime.dtype",
                status=CheckStatus.FAILED,
                detail=(f"Dtype {dtype!r} is not declared by {manifest.id} for device {device!r}"),
            )
        )
    else:
        checks.append(PreflightCheck(code="runtime.dtype", status="passed", detail=dtype))

    store = ModelAssetStore()
    asset = store.inspect(manifest, verify_hash=False)
    required_unmanaged = bool(
        manifest.checkpoint and manifest.checkpoint.required and asset.state is AssetState.UNMANAGED
    )
    if model_path is None and required_unmanaged:
        checks.append(
            PreflightCheck(
                code="model.asset",
                status=CheckStatus.FAILED,
                detail=f"Model {manifest.id!r} requires an explicit --model-path",
            )
        )
    else:
        try:
            resolved, digest, security = _resolve_model_path(manifest, model_path)
        except ValueError as exc:
            checks.append(
                PreflightCheck(code="model.asset", status=CheckStatus.FAILED, detail=str(exc))
            )
        else:
            checks.append(
                PreflightCheck(
                    code="model.asset",
                    status=CheckStatus.PASSED,
                    detail=str(resolved) if resolved else "no local checkpoint required",
                    data={"sha256": digest, "security": security},
                )
            )
    runtime = RuntimeContext(device=device, dtype=dtype, run_directory=output_root.resolve())
    available, detail = AdapterRegistry().get(manifest.adapter).availability(manifest, runtime)
    checks.append(
        PreflightCheck(
            code="runtime.available",
            status=CheckStatus.PASSED if available else CheckStatus.FAILED,
            detail=detail,
        )
    )
    artifact = manifest.checkpoint
    if artifact is None:
        license_status = CheckStatus.PASSED
        license_detail = "no external checkpoint licence"
    elif artifact.commercial_use is None or "review-required" in artifact.license:
        license_status = CheckStatus.WARNING
        license_detail = f"licence requires review: {artifact.license}"
    else:
        license_status = CheckStatus.PASSED
        license_detail = artifact.license
    checks.append(
        PreflightCheck(code="model.licence", status=license_status, detail=license_detail)
    )
    return checks


def _judge_checks(judges: list[str]) -> list[PreflightCheck]:
    readiness = probe_judge_readiness()["judges"]
    mapping = {
        "lpips": "lpips",
        "ocr": "paddleocr",
        "face": "facenet_identity",
        "redgradation": "source_redgradation",
        "face_artifact": "face_artifacts",
        "scoreboard": "lab_scoreboard",
    }
    checks: list[PreflightCheck] = []
    for judge in judges:
        key = mapping.get(judge)
        info = (
            readiness.get(key, {"ready": True, "detail": "built-in"})
            if key
            else {
                "ready": True,
                "detail": "built-in",
            }
        )
        checks.append(
            PreflightCheck(
                code=f"judge.{judge}",
                status=CheckStatus.PASSED if info.get("ready") else CheckStatus.FAILED,
                detail=str(info.get("detail") or "unknown"),
            )
        )
    return checks


def _validate_judge_names(judges: list[str]) -> None:
    unknown = sorted(set(judges) - set(KNOWN_JUDGES))
    if unknown:
        raise ValueError("Unknown judges: " + ", ".join(unknown))


def _session_identities(
    session_directories: list[Path],
) -> tuple[list[dict[str, Any]], list[PreflightCheck]]:
    identities: list[dict[str, Any]] = []
    checks: list[PreflightCheck] = []
    for requested in session_directories:
        root = requested.expanduser().resolve()
        record_path = root / "session.json"
        if not record_path.is_file():
            raise ValueError(f"Benchmark session record does not exist: {record_path}")
        try:
            session = BenchmarkSessionRecord.model_validate_json(
                record_path.read_text(encoding="utf-8")
            )
        except (OSError, ValueError) as exc:
            raise ValueError(f"Invalid benchmark session {record_path}: {exc}") from exc
        identities.append(
            {
                "path": str(root),
                "session_id": session.session_id,
                "session_record_sha256": sha256_file(record_path),
                "schema_version": session.schema_version,
            }
        )
        checks.append(
            PreflightCheck(
                code=f"session.{session.session_id}.integrity",
                status=CheckStatus.PASSED,
                detail=str(record_path),
            )
        )
    return identities, checks


def _latest_benchmark_session(output_root: Path) -> Path | None:
    if not output_root.is_dir():
        return None
    candidates = [
        path
        for path in output_root.iterdir()
        if path.is_dir() and (path / "session.json").is_file()
    ]
    return sorted(candidates, key=lambda path: path.name)[-1] if candidates else None


def _gain_map_check(entries: list[tuple[str, GainMapObservation]]) -> PreflightCheck:
    offenders = [
        {"id": label, "markers": [marker.value for marker in observation.markers]}
        for label, observation in entries
        if observation.present
    ]
    if offenders:
        return PreflightCheck(
            code="delivery.gain_map",
            status=CheckStatus.WARNING,
            detail=(
                "HDR gain map detected; current policy is strip; "
                "the HDR rendering will not be preserved"
            ),
            data={"policy": "strip", "offenders": offenders},
        )
    return PreflightCheck(
        code="delivery.gain_map",
        status=CheckStatus.PASSED,
        detail="no JPEG gain-map markers were observed on batch sources",
        data={"policy": "strip"},
    )


def _admits_single_lanczos_native16(
    *,
    model_id: str,
    inputs: list[ResolvedBatchInput],
    delivery_spec: DeliverySpec,
) -> bool:
    return (
        model_id == "lanczos"
        and delivery_spec.bit_depth == 16
        and delivery_spec.format in {DeliveryFormat.PNG, DeliveryFormat.TIFF}
        and len(inputs) == 1
        and inputs[0].bit_depth == 16
    )


def _run_bit_depth_check(
    engine_id: str, entries: list[tuple[str, int | None]]
) -> PreflightCheck:
    depths = [depth for _, depth in entries]
    max_depth = max((depth for depth in depths if depth is not None), default=8)
    if select_run_precision_path(engine_id, max_depth) is PrecisionPath.LANCZOS_NATIVE16:
        offenders = [
            {"id": label, "bit_depth": depth}
            for label, depth in entries
            if depth is not None and depth != 16
        ]
        if offenders:
            detail = (
                "lanczos-native16 admits 16-bit sources only: "
                + ", ".join(f"{item['id']}={item['bit_depth']}" for item in offenders)
            )
            return PreflightCheck(
                code="input.bit_depth",
                status=CheckStatus.FAILED,
                detail=detail,
                data={
                    "limit": 16,
                    "path": PrecisionPath.LANCZOS_NATIVE16.value,
                    "offenders": offenders,
                },
            )
        return PreflightCheck(
            code="input.bit_depth",
            status=CheckStatus.PASSED,
            detail="lanczos-native16 admits this 16-bit source; workers remain refused",
            data={"limit": 16, "path": PrecisionPath.LANCZOS_NATIVE16.value},
        )
    return _bit_depth_check(entries)


def _bit_depth_check(entries: list[tuple[str, int | None]]) -> PreflightCheck:
    offenders = [
        {"id": label, "bit_depth": depth}
        for label, depth in entries
        if depth is not None and depth > 8
    ]
    if offenders:
        detail = "16-bit source pixels are not accepted on the execution path: " + ", ".join(
            f"{item['id']}={item['bit_depth']}" for item in offenders
        )
        return PreflightCheck(
            code="input.bit_depth",
            status=CheckStatus.FAILED,
            detail=detail,
            data={"limit": 8, "offenders": offenders},
        )
    return PreflightCheck(
        code="input.bit_depth",
        status=CheckStatus.PASSED,
        detail="all execution inputs are 8-bit or lower",
        data={"limit": 8},
    )


def _precision_path_check(
    *,
    engine_id: str,
    source_bit_depth: int | None,
    dtype: str,
) -> PreflightCheck:
    depth = 8 if source_bit_depth is None else source_bit_depth
    admission = admit_precision(
        PrecisionRequest(
            engine_id=engine_id,
            source_bit_depth=depth,
            requested_dtype=dtype,
            path=select_run_precision_path(engine_id, depth),
        )
    )
    active = admission.admitted and admission.execution_readiness is ExecutionReadiness.ACTIVE
    return PreflightCheck(
        code="precision.path",
        status=CheckStatus.PASSED if active else CheckStatus.FAILED,
        detail="; ".join(admission.reasons),
        data=admission.model_dump(mode="json"),
    )


def _disk_check(output_root: Path, estimated: int) -> PreflightCheck:
    existing = output_root.expanduser().resolve()
    while not existing.exists() and existing != existing.parent:
        existing = existing.parent
    free = shutil.disk_usage(existing).free
    required = max(estimated, 16 * 1024 * 1024)
    return PreflightCheck(
        code="storage.capacity",
        status=CheckStatus.PASSED if free >= required else CheckStatus.FAILED,
        detail=f"{free} bytes free; {required} estimated minimum",
        data={"free_bytes": free, "required_bytes": required},
    )


def _resume_source_identity_changed(
    frozen: dict[str, Any],
    item: ResolvedBatchInput,
) -> bool:
    return (
        frozen.get("source_sha256") != item.source_sha256
        or frozen.get("source_has_alpha") != item.has_alpha
        or frozen.get("source_encoded_width") != item.encoded_width
        or frozen.get("source_encoded_height") != item.encoded_height
        or frozen.get("source_bit_depth") != item.bit_depth
        or frozen.get("source_exif_present") != item.exif_present
        or frozen.get("source_orientation") != item.exif_orientation
        or frozen.get("source_gps_present") != item.gps_present
        or frozen.get("source_thumbnail_present") != item.thumbnail_present
        or frozen.get("source_icc_profile_sha256") != item.icc_profile_sha256
        or frozen.get("source_gain_map") != item.gain_map.model_dump(mode="json")
    )


def _frozen_matches_envelope_output(
    frozen: dict[str, Any],
    *,
    relative_output: str,
    target_width: int,
    target_height: int,
    geometry: ResolvedBatchGeometry,
) -> bool:
    return (
        frozen.get("relative_output") == relative_output
        and frozen.get("target_width") == target_width
        and frozen.get("target_height") == target_height
        and frozen.get("geometry") == geometry.model_dump(mode="json")
    )


def _output_root_check(output_root: Path) -> PreflightCheck:
    resolved = output_root.expanduser().resolve()
    if resolved.exists() and not resolved.is_dir():
        return PreflightCheck(
            code="output.collision",
            status=CheckStatus.FAILED,
            detail=f"Output root is an existing file: {resolved}",
        )
    return PreflightCheck(
        code="output.collision",
        status=CheckStatus.PASSED,
        detail="unique run/session id will be allocated below the output root",
    )


def _plan(command, intent: dict[str, Any], checks: list[PreflightCheck], estimated: int):
    canonical = json.dumps(
        intent,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return PreflightPlan(
        command=command,
        plan_hash=hashlib.sha256(canonical).hexdigest(),
        intent=intent,
        checks=checks,
        can_execute=not any(check.status is CheckStatus.FAILED for check in checks),
        estimated_output_bytes=estimated,
    )


def _check_data(checks: list[PreflightCheck], code: str) -> dict[str, Any]:
    return next((dict(check.data) for check in checks if check.code == code), {})


def _manifest_fingerprint(manifest) -> str:
    canonical = json.dumps(
        manifest.model_dump(mode="json"),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def _protocol_versions(manifest) -> dict[str, Any]:
    worker = manifest.runtime.external_worker
    return {
        "preflight_plan": 1,
        "job_journal": 1,
        "model_manifest": manifest.schema_version,
        "run_record": 4,
        "benchmark_session": 4,
        "worker_protocol": worker.protocol_version if worker is not None else None,
    }
