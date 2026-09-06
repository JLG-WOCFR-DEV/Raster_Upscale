from __future__ import annotations

import re
import time
import traceback
import uuid
from collections.abc import Callable
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import yaml

from raster_upscale.adapters.base import (
    AdapterResult,
    InferenceRequest,
    ModelLoadRequest,
    RuntimeContext,
)
from raster_upscale.adapters.registry import AdapterRegistry
from raster_upscale.contracts.precision import (
    ExecutionReadiness,
    PrecisionPath,
    PrecisionRequest,
    admit_precision,
    pixel_precision_from_admission,
    select_run_precision_path,
)
from raster_upscale.env import getenv
from raster_upscale.image.geometry import resolve_target_geometry
from raster_upscale.image.io import PreparedImage, inspect_image, prepare_input, sha256_file
from raster_upscale.jobs.cancellation import CancellationToken, JobInterrupted
from raster_upscale.jobs.journal import JobJournal
from raster_upscale.jobs.schema import JobFingerprint, JobState
from raster_upscale.manifests.parameters import resolve_parameters
from raster_upscale.manifests.repository import ManifestRepository
from raster_upscale.manifests.schema import AdapterKind, ModelManifest
from raster_upscale.measurement import (
    BackendFamily,
    HardwareReceiptRecord,
    ReceiptScope,
    collect_hardware_receipt,
    cuda_allocated_memory_metric,
)
from raster_upscale.metrics.reference import compute_reference_metrics
from raster_upscale.metrics.seams import compute_seam_metrics
from raster_upscale.models.cache import AssetState, ModelAssetError, ModelAssetStore
from raster_upscale.models.provenance import (
    ReproducibilityRecord,
    build_reproducibility_record,
    unqualified_reproducibility,
)
from raster_upscale.models.security import ModelSecurityError, assess_model_artifact
from raster_upscale.postprocess.diagnostics import build_postprocess_diagnostics
from raster_upscale.progress import ProgressCallback, ProgressTracker
from raster_upscale.reporting.html import build_report
from raster_upscale.runs.environment import collect_environment
from raster_upscale.runs.memory import MemorySampler
from raster_upscale.runs.native16_lanczos import (
    execute_native16_lanczos_run,
    load_native16_source,
)
from raster_upscale.runs.runtime import (
    RuntimeResolutionRecord,
    RuntimeResolutionStatus,
    resolve_loaded_runtime,
    resolve_result_runtime,
    unresolved_runtime,
)
from raster_upscale.runs.runtime_cache import (
    RuntimeCacheIdentity,
    RuntimeCacheStatus,
    create_session_cache_directory,
    remove_session_cache_directory,
    resolve_runtime_cache_identity,
    unresolved_runtime_cache,
)
from raster_upscale.runs.schema import (
    ErrorRecord,
    GeometryRecord,
    RunRecord,
    RunRequestRecord,
    RunStatus,
    TimingRecord,
)
from raster_upscale.runs.session import ModelSession
from raster_upscale.storage import write_json_atomic, write_text_atomic
from raster_upscale.workers.isolation import network_isolation_backend


class RunExecutionError(RuntimeError):
    def __init__(self, message: str, run_directory: Path) -> None:
        super().__init__(message)
        self.run_directory = run_directory


class RunOrchestrator:
    def __init__(
        self,
        manifests: ManifestRepository | None = None,
        adapters: AdapterRegistry | None = None,
    ) -> None:
        self.manifests = manifests or ManifestRepository()
        self.adapters = adapters or AdapterRegistry()

    def open_session(
        self,
        *,
        model_id: str,
        session_directory: Path,
        device: str,
        dtype: str,
        seed: int | None,
        parameters: dict[str, Any],
        model_path: Path | None = None,
        cancellation: CancellationToken | None = None,
    ) -> ModelSession:
        """Load one model once so a benchmark can reuse it across many image runs."""
        manifest = self.manifests.get(model_id)
        effective_parameters = resolve_parameters(manifest, parameters)
        model_path, model_path_hash, model_security = _resolve_model_path(manifest, model_path)
        session_directory = session_directory.resolve()
        session_directory.mkdir(parents=True, exist_ok=False)
        runtime = RuntimeContext(
            device=device,
            dtype=dtype,
            run_directory=session_directory,
            cancellation=cancellation,
        )
        adapter = self.adapters.get(manifest.adapter)
        available, reason = adapter.availability(manifest, runtime)
        if not available:
            raise RuntimeError(f"Model '{model_id}' is unavailable: {reason}")
        runtime_cache_directory = create_session_cache_directory(manifest)
        runtime = RuntimeContext(
            device=device,
            dtype=dtype,
            run_directory=session_directory,
            cache_directory=runtime_cache_directory,
            cancellation=cancellation,
        )
        load_request = ModelLoadRequest(
            seed=seed,
            parameters=effective_parameters,
            model_path=model_path,
        )
        try:
            _check_cancellation(cancellation)
            started = time.perf_counter()
            loaded_model = adapter.load(manifest, runtime, load_request)
            _check_cancellation(cancellation)
            load_seconds = time.perf_counter() - started
            runtime_resolution = resolve_loaded_runtime(
                manifest,
                loaded_model,
                requested_device=device,
                requested_dtype=dtype,
            )
            actual_dtype = (
                runtime_resolution.resolved.dtype
                if runtime_resolution.resolved is not None
                else _loaded_model_actual_dtype(manifest, loaded_model, requested=dtype)
            )
            environment = collect_environment()
            try:
                provenance = build_reproducibility_record(
                    manifest=manifest,
                    parent_environment=environment.model_dump(mode="json"),
                    model_path=model_path,
                    model_path_sha256=model_path_hash,
                    loaded_model=loaded_model,
                )
            except (OSError, ValueError) as exc:
                provenance = unqualified_reproducibility(
                    f"provenance collection failed: {type(exc).__name__}: {exc}"
                )
            provenance = _qualify_provenance_with_runtime(provenance, runtime_resolution)
            hardware_receipt = _collect_execution_hardware_receipt(
                manifest=manifest,
                loaded_model=loaded_model,
                runtime=runtime_resolution,
                package_versions=environment.packages,
            )
            runtime_cache = resolve_runtime_cache_identity(
                manifest=manifest,
                runtime=runtime_resolution,
                provenance=provenance,
                parameters=effective_parameters,
                model_path_sha256=model_path_hash,
                hardware_receipt=hardware_receipt,
            )
            provenance = _qualify_provenance_with_runtime_cache(
                provenance,
                runtime_cache,
            )
            reproducibility_status: Literal["qualified", "unqualified"] = (
                "qualified" if not provenance.reasons else "unqualified"
            )
            return ModelSession(
                manifest=manifest,
                adapter=adapter,
                loaded_model=loaded_model,
                device=device,
                dtype=dtype,
                actual_dtype=actual_dtype,
                seed=seed,
                parameters=effective_parameters,
                model_path=model_path,
                model_path_sha256=model_path_hash,
                model_security=model_security,
                reproducibility_status=reproducibility_status,
                provenance=provenance,
                runtime=runtime_resolution,
                runtime_cache=runtime_cache,
                hardware_receipt=hardware_receipt,
                runtime_cache_directory=runtime_cache_directory,
                directory=session_directory,
                load_seconds=load_seconds,
            )
        except Exception:
            if "loaded_model" in locals():
                with suppress(Exception):
                    adapter.unload(loaded_model)
            with suppress(Exception):
                remove_session_cache_directory(runtime_cache_directory)
            raise

    def run(
        self,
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
        model_path: Path | None = None,
        reference_path: Path | None = None,
        context: dict[str, Any] | None = None,
        generate_report: bool = True,
        model_session: ModelSession | None = None,
        job_fingerprint: JobFingerprint | None = None,
        progress: ProgressCallback | None = None,
        cancellation: CancellationToken | None = None,
        prepare_hook: Callable[[RunRecord, Path], None] | None = None,
    ) -> tuple[RunRecord, Path]:
        manifest = self.manifests.get(model_id)
        effective_parameters = resolve_parameters(manifest, parameters)
        if model_session is not None:
            if model_path is not None and model_session.model_path is not None:
                if model_path.expanduser().resolve() != model_session.model_path.resolve():
                    raise ValueError("model path differs from the loaded model session")
            elif model_path is not None or model_session.model_path is not None:
                raise ValueError("model path differs from the loaded model session")
            model_path = model_session.model_path
            model_path_hash = model_session.model_path_sha256
            model_security = model_session.model_security
        else:
            model_path, model_path_hash, model_security = _resolve_model_path(
                manifest, model_path
            )
        if reference_path is not None and not reference_path.is_file():
            raise ValueError(f"Reference image does not exist: {reference_path}")
        reference_path_hash = sha256_file(reference_path) if reference_path else None

        if model_session is not None:
            model_session.assert_compatible(
                model_id=model_id,
                device=device,
                dtype=dtype,
                seed=seed,
                parameters=effective_parameters,
                model_path=model_path,
                model_path_sha256=model_path_hash,
            )

        if job_fingerprint is not None:
            if job_fingerprint.command != "run":
                raise ValueError("run execution requires a run job fingerprint")
            context_plan_hash = (context or {}).get("preflight_plan_hash")
            if context_plan_hash != job_fingerprint.plan_hash:
                raise ValueError("run job fingerprint does not match preflight_plan_hash")

        run_id = _make_run_id(model_id, source_path.stem)
        run_directory = output_root.resolve() / run_id
        artifacts_directory = run_directory / "artifacts"
        artifacts_directory.mkdir(parents=True, exist_ok=False)

        job_journal: JobJournal | None = None
        if job_fingerprint is not None:
            job_journal = JobJournal.create(run_directory / "job.json", job_fingerprint)
            job_journal.start()
        progress_tracker = ProgressTracker(
            progress,
            operation_id=job_journal.record.job_id if job_journal is not None else None,
        )

        record_context = dict(context or {})
        if job_journal is not None:
            record_context["job"] = {
                "job_id": job_journal.record.job_id,
                "journal": "job.json",
                "fingerprint": job_journal.record.fingerprint.value,
            }
        request_record = RunRequestRecord(
            model_id=model_id,
            source_path=str(source_path.resolve()),
            scale=scale,
            target_width=target_width,
            target_height=target_height,
            device=device,
            dtype=dtype,
            requested_dtype=dtype,
            actual_dtype=model_session.actual_dtype if model_session is not None else None,
            seed=seed,
            parameters=effective_parameters,
            model_path=str(model_path.resolve()) if model_path else None,
            model_path_sha256=model_path_hash,
            model_security=model_security,
            reference_path=str(reference_path.resolve()) if reference_path else None,
            reference_path_sha256=reference_path_hash,
        )
        environment = collect_environment()
        record = RunRecord(
            run_id=run_id,
            created_at=datetime.now(UTC),
            status=RunStatus.RUNNING,
            precision_status=(
                "verified" if request_record.actual_dtype is not None else "unverified"
            ),
            request=request_record,
            model_manifest=manifest.model_dump(mode="json"),
            reproducibility_status=(
                model_session.reproducibility_status
                if model_session is not None
                else "unqualified"
            ),
            provenance=(
                model_session.provenance
                if model_session is not None
                else unqualified_reproducibility("model assets have not been resolved")
            ),
            runtime=(
                model_session.runtime
                if model_session is not None
                else unresolved_runtime(
                    device=device,
                    dtype=dtype,
                    reason="runtime has not been loaded",
                )
            ),
            runtime_cache=(
                model_session.runtime_cache
                if model_session is not None
                else unresolved_runtime_cache("runtime cache has not been loaded")
            ),
            hardware_receipt=(
                model_session.hardware_receipt if model_session is not None else None
            ),
            environment=environment,
            context=record_context,
        )
        _write_record(run_directory, record)
        write_text_atomic(
            run_directory / "model-manifest.yaml",
            yaml.safe_dump(manifest.model_dump(mode="json"), sort_keys=False),
        )

        total_start = time.perf_counter()
        timings = TimingRecord()
        memory_sampler = MemorySampler()
        loaded_model: Any = None
        adapter = None
        owns_loaded_model = model_session is None
        runtime_cache_directory: Path | None = None

        try:
            _check_cancellation(cancellation)
            progress_tracker.begin(
                "prepare",
                total=1,
                unit="phase",
                message=f"Preparing {source_path.name}",
            )
            with memory_sampler:
                prepare_start = time.perf_counter()
                source_metadata = inspect_image(source_path)
                source_depth = 8 if source_metadata.bit_depth is None else source_metadata.bit_depth
                precision_path = select_run_precision_path(model_id, source_depth)
                admission = admit_precision(
                    PrecisionRequest(
                        engine_id=model_id,
                        source_bit_depth=source_depth,
                        requested_dtype=dtype,
                        path=precision_path,
                    )
                )
                if (
                    not admission.admitted
                    or admission.execution_readiness is not ExecutionReadiness.ACTIVE
                ):
                    raise ValueError("; ".join(admission.reasons))
                record.pixel_precision = pixel_precision_from_admission(admission)
                native16_result = None
                result: AdapterResult | None = None
                if precision_path is PrecisionPath.LANCZOS_NATIVE16:
                    if model_session is not None:
                        raise ValueError("native16 Lanczos runs do not reuse a model session")
                    if reference_path is not None:
                        raise ValueError("native16 Lanczos runs do not accept a reference image")
                    if float(effective_parameters.get("sharpening") or 0) != 0:
                        raise ValueError("native16 Lanczos does not apply uint8 unsharp masking")
                    native_source = load_native16_source(source_path)
                    geometry = resolve_target_geometry(
                        native_source.pixels.shape[1],
                        native_source.pixels.shape[0],
                        scale=scale,
                        target_width=target_width,
                        target_height=target_height,
                    )
                    native16_result = execute_native16_lanczos_run(
                        source_path,
                        native_source,
                        source_sha256=source_metadata.sha256,
                        width=geometry.target_width,
                        height=geometry.target_height,
                        normalized_path=artifacts_directory / "input-normalized.png",
                        output_png=artifacts_directory / "output.png",
                        output_tiff=artifacts_directory / "output.tif",
                    )
                    prepared = PreparedImage(
                        path=native16_result.normalized_path,
                        metadata=native16_result.normalized_metadata,
                    )
                else:
                    prepared = prepare_input(
                        source_path, artifacts_directory / "input-normalized.png"
                    )
                    geometry = resolve_target_geometry(
                        prepared.metadata.width,
                        prepared.metadata.height,
                        scale=scale,
                        target_width=target_width,
                        target_height=target_height,
                    )
                timings.prepare_seconds = time.perf_counter() - prepare_start

                record.input = {
                    "source": source_metadata.to_dict(),
                    "normalized": prepared.metadata.to_dict(),
                }
                record.geometry = GeometryRecord(**geometry.__dict__)
                record.artifacts["input_normalized"] = prepared.path.relative_to(
                    run_directory
                ).as_posix()

                prepared_reference = None
                if reference_path is not None:
                    reference_source_metadata = inspect_image(reference_path)
                    prepared_reference = prepare_input(
                        reference_path,
                        artifacts_directory / "reference-normalized.png",
                    )
                    if (
                        prepared_reference.metadata.width != geometry.target_width
                        or prepared_reference.metadata.height != geometry.target_height
                    ):
                        raise ValueError(
                            "Reference dimensions must match target geometry: "
                            f"{prepared_reference.metadata.width}×"
                            f"{prepared_reference.metadata.height} != "
                            f"{geometry.target_width}×{geometry.target_height}"
                        )
                    record.reference = {
                        "source": reference_source_metadata.to_dict(),
                        "normalized": prepared_reference.metadata.to_dict(),
                    }
                    record.artifacts["reference_normalized"] = (
                        prepared_reference.path.relative_to(run_directory).as_posix()
                    )
                if prepare_hook is not None:
                    prepare_hook(record, run_directory)
                progress_tracker.update(1, message="Input geometry resolved")
                _check_cancellation(cancellation)

                if native16_result is not None:
                    runtime = RuntimeContext(
                        device=device,
                        dtype=dtype,
                        run_directory=run_directory,
                        cancellation=cancellation,
                    )
                    adapter = self.adapters.get(manifest.adapter)
                    available, reason = adapter.availability(manifest, runtime)
                    if not available:
                        raise RuntimeError(f"Model '{model_id}' is unavailable: {reason}")
                    loaded_model = adapter.load(
                        manifest,
                        runtime,
                        ModelLoadRequest(
                            seed=seed,
                            parameters=effective_parameters,
                            model_path=model_path,
                        ),
                    )
                    record.runtime = resolve_loaded_runtime(
                        manifest,
                        loaded_model,
                        requested_device=device,
                        requested_dtype=dtype,
                    )
                    record.request.actual_dtype = (
                        record.runtime.resolved.dtype
                        if record.runtime.resolved is not None
                        else "uint8"
                    )
                    record.precision_status = "verified"
                    record.runtime_cache = resolve_runtime_cache_identity(
                        manifest=manifest,
                        runtime=record.runtime,
                        provenance=record.provenance,
                        parameters=effective_parameters,
                        model_path_sha256=model_path_hash,
                        hardware_receipt=record.hardware_receipt,
                    )
                    adapter.unload(loaded_model)
                    loaded_model = None
                    owns_loaded_model = False
                    result = AdapterResult(
                        output_path=native16_result.output_png,
                        warnings=native16_result.warnings,
                        artifacts={"output_tiff": native16_result.output_tiff},
                        metrics={
                            "actual_dtype": record.request.actual_dtype,
                            "working_precision": native16_result.resized.working_precision,
                            "clipped_color_samples": (
                                native16_result.resized.clipped_color_samples
                            ),
                            "clipped_alpha_samples": (
                                native16_result.resized.clipped_alpha_samples
                            ),
                        },
                    )
                    timings.infer_seconds = 0.0
                else:
                    if model_session is not None:
                        runtime_cache_directory = model_session.runtime_cache_directory
                    else:
                        runtime_cache_directory = create_session_cache_directory(manifest)
                    runtime = RuntimeContext(
                        device=device,
                        dtype=dtype,
                        run_directory=run_directory,
                        cache_directory=runtime_cache_directory,
                        cancellation=cancellation,
                    )
                    inference_request = InferenceRequest(
                        input_path=prepared.path,
                        output_path=artifacts_directory / "output.png",
                        geometry=geometry,
                        seed=seed,
                        parameters=effective_parameters,
                        model_path=model_path,
                    )

                if native16_result is None and model_session is not None:
                    adapter = model_session.adapter
                    loaded_model = model_session.loaded_model
                    use_index = model_session.mark_used()
                    record.context["model_session"] = {
                        "session_id": model_session.session_id,
                        "use_index": use_index,
                        "shared_load_seconds": model_session.load_seconds,
                    }
                    record.adapter_metrics["model_session_reused"] = True
                    record.adapter_metrics["model_session_use_index"] = use_index
                    progress_tracker.update(
                        1,
                        message=_runtime_cache_message(model_session.runtime_cache),
                    )
                    _check_cancellation(cancellation)
                elif native16_result is None:
                    adapter = self.adapters.get(manifest.adapter)
                    available, reason = adapter.availability(manifest, runtime)
                    if not available:
                        raise RuntimeError(f"Model '{model_id}' is unavailable: {reason}")
                    load_request = ModelLoadRequest(
                        seed=seed,
                        parameters=effective_parameters,
                        model_path=model_path,
                    )
                    progress_tracker.begin(
                        "model-load",
                        total=1,
                        unit="phase",
                        message="Loading model; this phase can take several minutes",
                    )
                    load_start = time.perf_counter()
                    loaded_model = adapter.load(manifest, runtime, load_request)
                    _check_cancellation(cancellation)
                    timings.load_seconds = time.perf_counter() - load_start
                    record.runtime = resolve_loaded_runtime(
                        manifest,
                        loaded_model,
                        requested_device=device,
                        requested_dtype=dtype,
                    )
                    record.request.actual_dtype = (
                        record.runtime.resolved.dtype
                        if record.runtime.resolved is not None
                        else _loaded_model_actual_dtype(
                            manifest,
                            loaded_model,
                            requested=dtype,
                        )
                    )
                    if record.request.actual_dtype is not None:
                        record.precision_status = "verified"
                    try:
                        record.provenance = build_reproducibility_record(
                            manifest=manifest,
                            parent_environment=environment.model_dump(mode="json"),
                            model_path=model_path,
                            model_path_sha256=model_path_hash,
                            loaded_model=loaded_model,
                        )
                    except (OSError, ValueError) as provenance_exc:
                        record.provenance = unqualified_reproducibility(
                            "provenance collection failed: "
                            f"{type(provenance_exc).__name__}: {provenance_exc}"
                        )
                    record.provenance = _qualify_provenance_with_runtime(
                        record.provenance,
                        record.runtime,
                    )
                    record.hardware_receipt = _collect_execution_hardware_receipt(
                        manifest=manifest,
                        loaded_model=loaded_model,
                        runtime=record.runtime,
                        package_versions=environment.packages,
                    )
                    record.reproducibility_status = (
                        "qualified" if not record.provenance.reasons else "unqualified"
                    )
                    record.runtime_cache = resolve_runtime_cache_identity(
                        manifest=manifest,
                        runtime=record.runtime,
                        provenance=record.provenance,
                        parameters=effective_parameters,
                        model_path_sha256=model_path_hash,
                        hardware_receipt=record.hardware_receipt,
                    )
                    record.provenance = _qualify_provenance_with_runtime_cache(
                        record.provenance,
                        record.runtime_cache,
                    )
                    record.reproducibility_status = (
                        "qualified" if not record.provenance.reasons else "unqualified"
                    )
                    record.adapter_metrics["model_session_reused"] = False
                    progress_tracker.update(
                        1,
                        message=_runtime_cache_message(record.runtime_cache),
                    )

                if native16_result is None:
                    if adapter is None:
                        raise RuntimeError("run has no model adapter")
                    progress_tracker.begin(
                        "inference",
                        total=1,
                        unit="image",
                        message=f"Upscaling {source_path.name}",
                    )
                    infer_start = time.perf_counter()
                    result = adapter.infer(loaded_model, manifest, runtime, inference_request)
                    timings.infer_seconds = time.perf_counter() - infer_start
                    progress_tracker.update(1, message="Inference completed")
                    _check_cancellation(cancellation)

                if result is None:
                    raise RuntimeError("run produced no adapter result")

                if owns_loaded_model:
                    if adapter is None:
                        raise RuntimeError("loaded model owner has no adapter")
                    unload_start = time.perf_counter()
                    adapter.unload(loaded_model)
                    loaded_model = None
                    remove_session_cache_directory(runtime_cache_directory)
                    runtime_cache_directory = None
                    timings.unload_seconds = time.perf_counter() - unload_start

                progress_tracker.begin(
                    "metrics",
                    total=1,
                    unit="phase",
                    message="Validating output and computing requested metrics",
                )
                _check_cancellation(cancellation)
                if native16_result is not None:
                    output_metadata = native16_result.output_metadata
                else:
                    output_metadata = inspect_image(result.output_path)
                if (
                    output_metadata.width != geometry.target_width
                    or output_metadata.height != geometry.target_height
                ):
                    raise ValueError(
                        "Model output dimensions do not match target geometry: "
                        f"{output_metadata.width}×{output_metadata.height} != "
                        f"{geometry.target_width}×{geometry.target_height}"
                    )
                record.output = output_metadata.to_dict()
                record.artifacts["output"] = result.output_path.relative_to(
                    run_directory
                ).as_posix()
                record.warnings.extend(result.warnings)
                record.adapter_metrics.update(_adapter_metrics_without_receipts(result.metrics))
                refresh_runtime_cache = False
                if manifest.adapter is AdapterKind.EXTERNAL:
                    one_shot_external = (
                        manifest.external_worker is not None
                        and manifest.external_worker.mode == "one-shot"
                    )
                    result_runtime = resolve_result_runtime(
                        manifest,
                        result.metrics,
                        requested_device=device,
                        requested_dtype=dtype,
                    )
                    if (
                        one_shot_external
                        and result_runtime.status is not RuntimeResolutionStatus.VERIFIED
                    ):
                        raise RuntimeError(
                            "one-shot worker response lacks a verified execution runtime"
                        )
                    if result_runtime.resolved is not None:
                        if (
                            record.runtime.status is RuntimeResolutionStatus.VERIFIED
                            and record.runtime != result_runtime
                        ):
                            raise RuntimeError(
                                "external worker result runtime contradicts the loaded session"
                            )
                        if record.runtime.status is RuntimeResolutionStatus.UNVERIFIED:
                            record.request.actual_dtype = result_runtime.resolved.dtype
                            record.precision_status = "verified"
                            record.provenance = _qualify_provenance_with_runtime(
                                record.provenance,
                                result_runtime,
                            )
                            refresh_runtime_cache = True
                        record.runtime = result_runtime
                    result_receipt = _hardware_receipt_from_metrics(result.metrics)
                    if one_shot_external and result_receipt is None:
                        raise RuntimeError(
                            "one-shot worker response lacks a valid execution hardware receipt"
                        )
                    if result_receipt is not None:
                        _assert_external_hardware_receipt_matches_runtime(
                            result_receipt,
                            record.runtime,
                        )
                        if record.hardware_receipt is not None:
                            _assert_compatible_hardware_receipts(
                                record.hardware_receipt,
                                result_receipt,
                            )
                        record.hardware_receipt = result_receipt
                        refresh_runtime_cache = True
                if refresh_runtime_cache:
                    record.runtime_cache = resolve_runtime_cache_identity(
                        manifest=manifest,
                        runtime=record.runtime,
                        provenance=record.provenance,
                        parameters=effective_parameters,
                        model_path_sha256=model_path_hash,
                        hardware_receipt=record.hardware_receipt,
                    )
                    record.provenance = _qualify_provenance_with_runtime_cache(
                        record.provenance,
                        record.runtime_cache,
                    )
                record.reproducibility_status = (
                    "qualified" if not record.provenance.reasons else "unqualified"
                )
                resolved_dtype = result.metrics.get("actual_dtype")
                if not isinstance(resolved_dtype, str) or not resolved_dtype:
                    resolved_dtype = record.request.actual_dtype
                if isinstance(resolved_dtype, str) and resolved_dtype:
                    resolved_dtype = _normalise_dtype_name(resolved_dtype)
                    if (
                        record.runtime.resolved is not None
                        and resolved_dtype != record.runtime.resolved.dtype
                    ):
                        raise RuntimeError(
                            "inference result dtype contradicts the resolved load runtime: "
                            f"{resolved_dtype!r} != {record.runtime.resolved.dtype!r}"
                        )
                    record.request.actual_dtype = resolved_dtype
                    record.precision_status = "verified"
                if model_session is not None and manifest.adapter is AdapterKind.EXTERNAL:
                    _synchronize_external_model_session(model_session, record)
                alpha_preserved = not prepared.metadata.has_alpha or output_metadata.has_alpha
                icc_preserved = (
                    prepared.metadata.icc_profile_sha256 == output_metadata.icc_profile_sha256
                )
                record.adapter_metrics["technical_alpha_preserved"] = alpha_preserved
                record.adapter_metrics["technical_icc_preserved"] = icc_preserved
                if not alpha_preserved:
                    record.warnings.append("The model output lost the input alpha channel.")
                if prepared.metadata.icc_profile_sha256 and not icc_preserved:
                    record.warnings.append(
                        "The model output did not preserve the input ICC profile."
                    )
                if native16_result is None and prepared_reference is not None:
                    record.quality_metrics.update(
                        compute_reference_metrics(
                            result.output_path,
                            prepared_reference.path,
                            include_lpips=_lpips_enabled(),
                        )
                    )
                    family = str((record_context or {}).get("family") or "")
                    if _ocr_enabled() and family in {"text-ui-document", "technical"}:
                        from raster_upscale.metrics.ocr import (
                            compute_ocr_consistency_metrics,
                            get_default_ocr_engine,
                        )

                        try:
                            record.quality_metrics.update(
                                compute_ocr_consistency_metrics(
                                    result.output_path,
                                    prepared_reference.path,
                                    engine=get_default_ocr_engine(),
                                )
                            )
                        except Exception as ocr_exc:
                            record.warnings.append(f"OCR metrics skipped: {ocr_exc}")
                vertical_boundaries = _integer_metric_list(
                    result.metrics.get("tile_vertical_boundaries_px")
                )
                horizontal_boundaries = _integer_metric_list(
                    result.metrics.get("tile_horizontal_boundaries_px")
                )
                if native16_result is None and (vertical_boundaries or horizontal_boundaries):
                    seam_metrics, seam_preview = compute_seam_metrics(
                        result.output_path,
                        vertical_boundaries=tuple(vertical_boundaries),
                        horizontal_boundaries=tuple(horizontal_boundaries),
                        reference_path=(
                            prepared_reference.path if prepared_reference is not None else None
                        ),
                        source_path=prepared.path,
                        preview_path=artifacts_directory / "seam-analysis.png",
                    )
                    record.quality_metrics.update(seam_metrics)
                    record.adapter_metrics["seam_diagnostics_generated"] = True
                    if seam_preview is not None:
                        record.artifacts["seam_analysis_preview"] = seam_preview.relative_to(
                            run_directory
                        ).as_posix()
                if native16_result is None:
                    try:
                        build_postprocess_diagnostics(
                            run_directory=run_directory,
                            record=record,
                            input_path=prepared.path,
                            output_path=result.output_path,
                            vertical_boundaries=tuple(vertical_boundaries),
                            horizontal_boundaries=tuple(horizontal_boundaries),
                        )
                    except (OSError, ValueError) as diagnostics_exc:
                        record.warnings.append(
                            f"Reference-free postprocess diagnostics skipped: {diagnostics_exc}"
                        )
                for name, artifact_path in result.artifacts.items():
                    record.artifacts[name] = artifact_path.relative_to(
                        run_directory
                    ).as_posix()

                if "gpu_peak_memory_mb" in result.metrics:
                    record.memory.gpu_peak_memory_mb = float(result.metrics["gpu_peak_memory_mb"])
                if "gpu_peak_memory_bytes" in result.metrics:
                    metric = cuda_allocated_memory_metric(
                        int(result.metrics["gpu_peak_memory_bytes"])
                    )
                    record.memory.accelerator_metrics[metric.metric_id] = metric
                progress_tracker.update(1, message="Output validation completed")
                _check_cancellation(cancellation)

            memory = memory_sampler.result()
            record.memory.rss_start_mb = round(memory.start_mb, 3)
            record.memory.rss_peak_mb = round(memory.peak_mb, 3)
            record.memory.rss_end_mb = round(memory.end_mb, 3)

            record.status = RunStatus.SUCCEEDED
            record.completed_at = datetime.now(UTC)
            timings.total_seconds = time.perf_counter() - total_start
            record.timings = timings

            if generate_report:
                _check_cancellation(cancellation)
                progress_tracker.begin(
                    "report",
                    total=1,
                    unit="report",
                    message="Building the run report",
                )
                record.artifacts["report"] = "report.html"
                report_start = time.perf_counter()
                report_path = build_report(run_directory, record)
                timings.report_seconds = time.perf_counter() - report_start
                record.artifacts["report"] = report_path.relative_to(
                    run_directory
                ).as_posix()
                progress_tracker.update(1, message="Run report written")

            timings.total_seconds = time.perf_counter() - total_start
            record.timings = timings
            progress_tracker.begin(
                "finalize",
                total=1,
                unit="record",
                message="Publishing canonical run evidence",
            )
            _check_cancellation(cancellation)
            _write_record(run_directory, record)
            progress_tracker.update(1, message="Canonical run evidence published")
            if job_journal is not None:
                job_journal.succeed(
                    {
                        "run_id": record.run_id,
                        "run_record": "run.json",
                        "run_record_sha256": sha256_file(run_directory / "run.json"),
                        "output": record.artifacts["output"],
                        "reproducibility_status": record.reproducibility_status,
                    }
                )
            return record, run_directory

        except JobInterrupted as exc:
            exc.details.setdefault("run_directory", str(run_directory))
            exc.details.setdefault("run_id", record.run_id)
            record.adapter_metrics["interruption"] = {
                "source": exc.source,
                "reason": str(exc),
            }
            worker_state = getattr(loaded_model, "state", None)
            if worker_state is not None:
                record.adapter_metrics["worker_session_state_at_interruption"] = str(
                    getattr(worker_state, "value", worker_state)
                )
            worker_directory = run_directory / "worker"
            for name in ("request.json", "response.json", "stdout.txt", "stderr.txt"):
                artifact = worker_directory / name
                if artifact.is_file():
                    record.artifacts[f"worker_{artifact.stem}"] = artifact.relative_to(
                        run_directory
                    ).as_posix()
            if owns_loaded_model and loaded_model is not None and adapter is not None:
                with suppress(BaseException):
                    adapter.unload(loaded_model)
            timings.total_seconds = time.perf_counter() - total_start
            record.timings = timings
            memory = memory_sampler.result()
            record.memory.rss_start_mb = round(memory.start_mb, 3)
            record.memory.rss_peak_mb = round(memory.peak_mb, 3)
            record.memory.rss_end_mb = round(memory.end_mb, 3)
            record.status = RunStatus.FAILED
            record.completed_at = datetime.now(UTC)
            record.error = ErrorRecord(
                type=type(exc).__name__,
                message=str(exc),
                traceback_path=None,
            )
            record.warnings.append(
                "Execution was interrupted; job.json is the authoritative resumable state."
            )
            _write_record(run_directory, record)
            if job_journal is not None and job_journal.record.state is JobState.RUNNING:
                with suppress(Exception):
                    job_journal.interrupt(
                        reason=str(exc),
                        details={
                            "run_id": record.run_id,
                            "source": exc.source,
                        },
                    )
            raise

        except Exception as exc:
            if owns_loaded_model and loaded_model is not None and adapter is not None:
                try:  # noqa: SIM105 - unload failures must not hide the original exception
                    adapter.unload(loaded_model)
                except Exception:
                    pass
            traceback_path = run_directory / "traceback.txt"
            traceback_path.write_text(traceback.format_exc(), encoding="utf-8")
            timings.total_seconds = time.perf_counter() - total_start
            record.timings = timings
            memory = memory_sampler.result()
            record.memory.rss_start_mb = round(memory.start_mb, 3)
            record.memory.rss_peak_mb = round(memory.peak_mb, 3)
            record.memory.rss_end_mb = round(memory.end_mb, 3)
            record.status = RunStatus.FAILED
            record.completed_at = datetime.now(UTC)
            record.error = ErrorRecord(
                type=type(exc).__name__,
                message=str(exc),
                traceback_path=traceback_path.name,
            )
            record.artifacts["traceback"] = traceback_path.name
            _write_record(run_directory, record)
            if job_journal is not None and job_journal.record.state is JobState.RUNNING:
                # The run record and original exception remain the primary evidence;
                # a journal persistence failure must not replace them.
                with suppress(Exception):
                    job_journal.fail(
                        exc,
                        code="run.execution",
                        details={"run_id": record.run_id},
                    )
            raise RunExecutionError(str(exc), run_directory) from exc
        finally:
            if owns_loaded_model:
                with suppress(Exception):
                    remove_session_cache_directory(runtime_cache_directory)


def _check_cancellation(cancellation: CancellationToken | None) -> None:
    if cancellation is not None:
        cancellation.raise_if_requested()


def _resolve_model_path(
    manifest: ModelManifest,
    model_path: Path | None,
) -> tuple[Path | None, str | None, dict[str, Any] | None]:
    store = ModelAssetStore()
    required_assets = [asset for asset in manifest.assets if asset.required]
    if model_path is None and required_assets:
        try:
            directory = store.require_asset_directory(manifest)
        except ModelAssetError as exc:
            raise ValueError(str(exc)) from exc
        return (
            directory,
            None,
            {
                "format": "multi-asset-directory",
                "trust_decision": "preferred",
                "scanner": "pinned-assets-sha256-v1",
                "assets": [
                    {
                        "id": asset.id,
                        "sha256": asset.sha256,
                        "serialization": asset.serialization,
                    }
                    for asset in required_assets
                ],
            },
        )
    managed = store.inspect(manifest, verify_hash=False)
    if model_path is None and managed.state is not AssetState.UNMANAGED:
        try:
            resolved = store.require(manifest)
        except ModelAssetError as exc:
            raise ValueError(str(exc)) from exc
        try:
            security = assess_model_artifact(
                resolved,
                manifest,
                isolation_backend=network_isolation_backend(),
            )
        except ModelSecurityError as exc:
            raise ValueError(str(exc)) from exc
        return resolved, security.sha256, security.to_dict()
    if model_path is None:
        return None, None, None

    resolved = model_path.expanduser().resolve()
    if resolved.is_dir():
        try:
            directory = store.verify_external_asset_directory(manifest, resolved)
        except ModelAssetError as exc:
            raise ValueError(str(exc)) from exc
        required_assets = [asset for asset in manifest.assets if asset.required]
        return (
            directory,
            None,
            {
                "format": "multi-asset-directory",
                "trust_decision": "preferred",
                "scanner": "pinned-assets-sha256-v1",
                "assets": [
                    {
                        "id": asset.id,
                        "sha256": asset.sha256,
                        "serialization": asset.serialization,
                    }
                    for asset in required_assets
                ],
            },
        )
    if not resolved.is_file():
        raise ValueError(f"Model checkpoint does not exist: {resolved}")
    try:
        security = assess_model_artifact(
            resolved,
            manifest,
            isolation_backend=network_isolation_backend(),
        )
    except ModelSecurityError as exc:
        raise ValueError(str(exc)) from exc
    return resolved, security.sha256, security.to_dict()


def _loaded_model_actual_dtype(
    manifest: ModelManifest,
    loaded_model: Any,
    *,
    requested: str,
) -> str | None:
    ready_metrics = getattr(loaded_model, "ready_metrics", None)
    if isinstance(ready_metrics, dict):
        for key in ("actual_dtype", "dtype", "precision"):
            resolved = ready_metrics.get(key)
            if isinstance(resolved, str) and resolved:
                return _normalise_dtype_name(resolved)
    if isinstance(loaded_model, dict):
        resolved = loaded_model.get("model_dtype")
        if resolved is not None:
            return _normalise_dtype_name(str(resolved))
    if manifest.adapter is AdapterKind.LANCZOS:
        return "uint8" if requested == "auto" else requested
    return None


def _normalise_dtype_name(value: str) -> str:
    lowered = value.lower()
    if "bfloat16" in lowered or lowered == "bf16":
        return "bf16"
    if "float16" in lowered or lowered == "fp16":
        return "fp16"
    if "float32" in lowered or lowered == "fp32":
        return "fp32"
    return value


def _collect_execution_hardware_receipt(
    *,
    manifest: ModelManifest,
    loaded_model: Any,
    runtime: RuntimeResolutionRecord,
    package_versions: dict[str, str | None],
) -> HardwareReceiptRecord | None:
    """Return the receipt produced where inference actually executes.

    External workers must report their own receipt. Querying the parent process would
    describe the wrong Python environment and, for remote/isolated runtimes, potentially
    the wrong accelerator.
    """

    if manifest.adapter is AdapterKind.EXTERNAL:
        ready_metrics = getattr(loaded_model, "ready_metrics", None)
        receipt = _hardware_receipt_from_metrics(ready_metrics)
        if receipt is not None:
            _assert_external_hardware_receipt_matches_runtime(receipt, runtime)
        return receipt
    if runtime.resolved is None:
        return None
    torch_module = loaded_model.get("torch") if isinstance(loaded_model, dict) else None
    try:
        return collect_hardware_receipt(
            scope=ReceiptScope.EXECUTION,
            backend_family=_backend_family(runtime.resolved.device),
            runtime_id=runtime.resolved.runtime_id,
            framework=runtime.resolved.framework,
            provider=runtime.resolved.provider,
            requested_device=runtime.requested.device,
            resolved_device=runtime.resolved.device,
            requested_dtype=runtime.requested.dtype,
            resolved_dtype=runtime.resolved.dtype,
            package_versions=package_versions,
            torch_module=torch_module,
            device_index=_device_index(runtime.resolved.device),
        )
    except (AttributeError, ImportError, OSError, RuntimeError, TypeError, ValueError):
        # Receipt failure must make qualification fail closed, not discard the run itself.
        return None


def _hardware_receipt_from_metrics(metrics: Any) -> HardwareReceiptRecord | None:
    if not isinstance(metrics, dict):
        return None
    payload = metrics.get("hardware_receipt")
    if payload is None and isinstance(metrics.get("worker_ready_metrics"), dict):
        payload = metrics["worker_ready_metrics"].get("hardware_receipt")
    if payload is None:
        return None
    try:
        return HardwareReceiptRecord.model_validate(payload)
    except ValueError as exc:
        raise RuntimeError(
            "external worker supplied an invalid hardware receipt"
        ) from exc


def _adapter_metrics_without_receipts(metrics: dict[str, Any]) -> dict[str, Any]:
    """Keep the canonical typed receipt as the only receipt stored in a run."""

    sanitized = dict(metrics)
    sanitized.pop("hardware_receipt", None)
    ready_metrics = sanitized.get("worker_ready_metrics")
    if isinstance(ready_metrics, dict):
        sanitized_ready = dict(ready_metrics)
        sanitized_ready.pop("hardware_receipt", None)
        sanitized["worker_ready_metrics"] = sanitized_ready
    return sanitized


def _assert_compatible_hardware_receipts(
    expected: HardwareReceiptRecord,
    observed: HardwareReceiptRecord,
) -> None:
    if expected.hardware_identity_sha256 != observed.hardware_identity_sha256:
        raise RuntimeError("external worker hardware identity changed within a model session")
    if (
        expected.source_identity.source_identity_sha256
        != observed.source_identity.source_identity_sha256
    ):
        raise RuntimeError("external worker source identity changed within a model session")


def _assert_external_hardware_receipt_matches_runtime(
    receipt: HardwareReceiptRecord,
    runtime: RuntimeResolutionRecord,
) -> None:
    errors: list[str] = []
    if receipt.scope is not ReceiptScope.EXECUTION:
        errors.append("scope is not execution")
    if runtime.status is not RuntimeResolutionStatus.VERIFIED or runtime.resolved is None:
        errors.append("runtime resolution is not verified")
    else:
        resolved = runtime.resolved
        if receipt.backend_family is not _backend_family(resolved.device):
            errors.append("backend does not match resolved device")
        comparisons = (
            ("runtime_id", receipt.runtime.runtime_id, resolved.runtime_id),
            ("framework", receipt.runtime.framework, resolved.framework),
            ("provider", receipt.runtime.provider, resolved.provider),
            ("resolved_device", receipt.runtime.resolved_device, resolved.device),
            ("resolved_dtype", receipt.runtime.resolved_dtype, resolved.dtype),
        )
        errors.extend(
            f"{label} does not match resolved runtime"
            for label, observed, expected in comparisons
            if observed != expected
        )
    if errors:
        raise RuntimeError(
            "external worker hardware receipt contradicts resolved runtime: "
            + "; ".join(errors)
        )


def _synchronize_external_model_session(
    model_session: ModelSession,
    record: RunRecord,
) -> None:
    if model_session.hardware_receipt is not None and record.hardware_receipt is not None:
        _assert_compatible_hardware_receipts(
            model_session.hardware_receipt,
            record.hardware_receipt,
        )
    model_session.actual_dtype = record.request.actual_dtype
    model_session.reproducibility_status = record.reproducibility_status
    model_session.provenance = record.provenance
    model_session.runtime = record.runtime
    model_session.runtime_cache = record.runtime_cache
    model_session.hardware_receipt = record.hardware_receipt


def _backend_family(device: str) -> BackendFamily:
    family = device.lower().split(":", maxsplit=1)[0]
    try:
        return BackendFamily(family)
    except ValueError:
        return BackendFamily.OTHER


def _device_index(device: str) -> int:
    _, separator, raw_index = device.partition(":")
    if not separator:
        return 0
    try:
        return int(raw_index)
    except ValueError:
        return 0


def _qualify_provenance_with_runtime(
    provenance: ReproducibilityRecord,
    runtime: RuntimeResolutionRecord,
) -> ReproducibilityRecord:
    base_reasons = [
        reason
        for reason in provenance.reasons
        if not reason.startswith("runtime unverified: ")
    ]
    runtime_reasons = [f"runtime unverified: {reason}" for reason in runtime.reasons]
    reasons = list(dict.fromkeys([*base_reasons, *runtime_reasons]))
    return provenance.model_copy(update={"reasons": reasons})


def _qualify_provenance_with_runtime_cache(
    provenance: ReproducibilityRecord,
    runtime_cache: RuntimeCacheIdentity,
) -> ReproducibilityRecord:
    base_reasons = [
        reason
        for reason in provenance.reasons
        if not reason.startswith("runtime cache unverified: ")
    ]
    cache_reasons = (
        [
            f"runtime cache unverified: {reason}"
            for reason in runtime_cache.reasons
        ]
        if runtime_cache.status is RuntimeCacheStatus.UNVERIFIED
        else []
    )
    reasons = list(dict.fromkeys([*base_reasons, *cache_reasons]))
    return provenance.model_copy(update={"reasons": reasons})


def _runtime_cache_message(runtime_cache: RuntimeCacheIdentity) -> str:
    if runtime_cache.status is RuntimeCacheStatus.DISABLED:
        return "Model loaded; runtime cache disabled"
    key = runtime_cache.key_sha256[:12] if runtime_cache.key_sha256 else "unresolved"
    return (
        f"Model loaded; runtime cache {runtime_cache.status.value} "
        f"({runtime_cache.isolation}, key {key})"
    )


def _write_record(run_directory: Path, record: RunRecord) -> None:
    write_json_atomic(run_directory / "run.json", record.model_dump(mode="json"))


def _make_run_id(model_id: str, source_stem: str) -> str:
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    safe_stem = re.sub(r"[^a-zA-Z0-9-]+", "-", source_stem).strip("-").lower()[:32]
    suffix = uuid.uuid4().hex[:8]
    return f"{timestamp}_{model_id}_{safe_stem or 'image'}_{suffix}"


def _integer_metric_list(value: Any) -> list[int]:
    if not isinstance(value, (list, tuple)):
        return []
    result: list[int] = []
    for item in value:
        if isinstance(item, bool) or not isinstance(item, (int, float)):
            continue
        result.append(int(round(item)))
    return result


def _lpips_enabled() -> bool:
    """LPIPS is optional and relatively heavy; enable with RASTER_UPSCALE_ENABLE_LPIPS=1."""

    return (getenv("RASTER_UPSCALE_ENABLE_LPIPS", "") or "").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


def _ocr_enabled() -> bool:
    """PaddleOCR consistency metrics; enable with RASTER_UPSCALE_ENABLE_OCR=1."""
    from raster_upscale.metrics.ocr import ocr_enabled

    return ocr_enabled()
