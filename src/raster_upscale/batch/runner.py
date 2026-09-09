from __future__ import annotations

import uuid
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, cast

from raster_upscale.batch.delivery import (
    encode_delivery_atomic,
    recover_matching_delivery,
)
from raster_upscale.batch.geometry import BatchGeometryRequest, GeometryMode
from raster_upscale.batch.identity import reorder_by_item_id
from raster_upscale.batch.overrides import (
    apply_item_format_overrides,
    apply_item_geometry_overrides,
    apply_item_model_overrides,
    apply_item_parameter_overrides,
)
from raster_upscale.batch.schema import (
    BatchInputRecord,
    BatchItemAttempt,
    BatchItemExecutionSource,
    BatchItemRecord,
    BatchItemStatus,
    BatchRecord,
    DeliverySpec,
    build_item_execution,
    sync_inherited_executions,
)
from raster_upscale.image.io import inspect_image, sha256_file
from raster_upscale.jobs.cancellation import (
    CancellationToken,
    JobInterrupted,
    PauseRequest,
    PauseToken,
)
from raster_upscale.jobs.journal import JobJournal, JobJournalError
from raster_upscale.jobs.schema import JobFingerprint, JobState
from raster_upscale.manifests.parameters import resolve_parameters
from raster_upscale.manifests.repository import ManifestRepository
from raster_upscale.planning.preflight import PreflightPlan
from raster_upscale.progress import ProgressCallback, ProgressTracker, ProgressUpdate
from raster_upscale.recipes.artifacts import attach_recipe_artifacts
from raster_upscale.recipes.schema import UpscaleRecipe
from raster_upscale.runs.orchestrator import RunExecutionError, RunOrchestrator
from raster_upscale.runs.schema import RunRecord, RunStatus
from raster_upscale.runs.session import ModelSession, model_session_key
from raster_upscale.storage import write_json_atomic

BatchAttemptStatus = Literal["succeeded", "failed", "skipped", "interrupted", "invalidated"]
ConflictPolicyValue = Literal["fail", "skip", "rename", "overwrite"]


class BatchRunner:
    def __init__(self, orchestrator: RunOrchestrator | None = None) -> None:
        self.orchestrator = orchestrator or RunOrchestrator()

    def run(
        self,
        *,
        plan: PreflightPlan,
        job_fingerprint: JobFingerprint,
        progress: ProgressCallback | None = None,
        cancellation: CancellationToken | None = None,
        pause: PauseToken | None = None,
        resume_batch: Path | None = None,
        rerun_failed: bool = False,
        rerun_items: set[str] | None = None,
        retry: int = 0,
        item_parameter_overrides: dict[str, dict[str, Any]] | None = None,
        item_geometry_overrides: dict[str, BatchGeometryRequest] | None = None,
        item_format_overrides: dict[str, dict[str, Any]] | None = None,
        item_model_overrides: dict[str, str] | None = None,
        item_order: list[str] | None = None,
    ) -> tuple[BatchRecord, Path]:
        if plan.command != "batch.run" or job_fingerprint.command != "batch.run":
            raise ValueError("batch execution requires a batch.run plan and fingerprint")
        if plan.plan_hash != job_fingerprint.plan_hash:
            raise ValueError("batch fingerprint does not match the plan hash")
        if retry < 0:
            raise ValueError("retry cannot be negative")
        intent = plan.intent
        recipe = UpscaleRecipe.model_validate(intent["recipe"])
        output_root = Path(str(intent["output_root"])).expanduser().resolve()
        output_directory = Path(str(intent["output_directory"])).expanduser().resolve()
        _validate_planned_sources(intent)
        resumed = resume_batch is not None
        journal: JobJournal
        if resume_batch is not None:
            batch_directory = resume_batch.expanduser().resolve()
            if batch_directory.parent != output_root:
                raise ValueError("resume batch parent does not match the evidence output root")
            try:
                record = BatchRecord.model_validate_json(
                    (batch_directory / "batch.json").read_text(encoding="utf-8")
                )
                journal = JobJournal.open(batch_directory / "job.json")
                journal.resume(job_fingerprint)
            except (OSError, ValueError, JobJournalError) as exc:
                raise ValueError(f"batch resume refused: {exc}") from exc
            if record.plan_hash != plan.plan_hash:
                raise ValueError("batch record plan hash differs from the resume plan")
            if item_order:
                raise ValueError("resume refuses a new item order; the frozen list order is kept")
            if (
                item_parameter_overrides
                or item_geometry_overrides
                or item_format_overrides
                or item_model_overrides
            ):
                raise ValueError("resume refuses new item overlays or a new item order")
            record.completed_at = None
            record.error = None
        else:
            batch_id = _make_batch_id()
            batch_directory = output_root / batch_id
            batch_directory.mkdir(parents=True, exist_ok=False)
            model_id = str(intent["model_id"])
            geometry_request = BatchGeometryRequest.model_validate(intent["geometry_request"])
            delivery_spec = DeliverySpec.model_validate(intent["delivery"])
            parameters = dict(intent.get("parameters") or {})
            record = BatchRecord(
                batch_id=batch_id,
                created_at=datetime.now(UTC),
                plan_hash=plan.plan_hash,
                model_id=model_id,
                device=str(intent["device"]),
                dtype=str(intent["dtype"]),
                seed=intent.get("seed"),
                scale=(float(intent["scale"]) if intent.get("scale") is not None else None),
                geometry_request=geometry_request,
                parameters=parameters,
                output_root=str(output_root),
                output_directory=str(output_directory),
                preserve_tree=bool(intent.get("preserve_tree")),
                name_suffix=str(intent.get("name_suffix") or ""),
                name_template=intent.get("name_template"),
                conflict_policy=cast(ConflictPolicyValue, str(intent["conflict_policy"])),
                delivery_spec=delivery_spec,
                pipeline=dict(intent["pipeline"]),
                items=[
                    BatchItemRecord(
                        input=BatchInputRecord.model_validate(item),
                        execution=build_item_execution(
                            source=BatchItemExecutionSource.INHERIT,
                            model_id=model_id,
                            parameters=parameters,
                            geometry_request=geometry_request,
                            delivery_spec=delivery_spec,
                        ),
                    )
                    for item in intent["inputs"]
                ],
            )
            if item_order:
                record.items = reorder_by_item_id(
                    record.items,
                    lambda item: item.input.item_id,
                    item_order,
                )
            if item_parameter_overrides:
                apply_item_parameter_overrides(record, item_parameter_overrides)
            if item_geometry_overrides:
                apply_item_geometry_overrides(record, item_geometry_overrides)
            if item_format_overrides:
                apply_item_format_overrides(record, item_format_overrides)
            if item_model_overrides:
                apply_item_model_overrides(record, item_model_overrides)
            record.parameters = resolve_parameters(
                ManifestRepository().get(record.model_id),
                record.parameters,
            )
            sync_inherited_executions(record)
            _write_batch(batch_directory, record)
            journal = JobJournal.create(batch_directory / "job.json", job_fingerprint)
            journal.start()

        record.model_session["job"] = {
            "job_id": journal.record.job_id,
            "journal": "job.json",
            "fingerprint": journal.record.fingerprint.value,
        }
        record.model_session["recipe"] = recipe.model_dump(mode="json")
        record.model_session.pop("pause", None)
        pending = _prepare_items_for_attempt(
            record,
            batch_directory=batch_directory,
            delivery_root=output_directory,
            rerun_failed=rerun_failed or retry > 0,
            rerun_items=rerun_items,
        )
        record.model_session["resumed"] = resumed
        record.model_session["resume_count"] = len(journal.record.attempts) - 1
        _write_batch(batch_directory, record)
        tracker = ProgressTracker(progress, operation_id=journal.record.job_id)
        tracker.begin(
            "batch-files",
            total=len(record.items),
            unit="files",
            message=(
                f"Processing {len(pending)} files; "
                f"reusing {len(record.items) - len(pending)} durable outcomes"
            ),
        )
        completed = len(record.items) - len(pending)
        if completed:
            tracker.update(completed, message=f"Reused {completed} durable outcomes")

        inference_items: list[BatchItemRecord] = []
        for item in pending:
            if item.input.conflict_action == "skip":
                item.status = BatchItemStatus.SKIPPED
                item.error = None
                _append_attempt(item, status="skipped")
                completed += 1
                _write_batch(batch_directory, record)
                tracker.update(completed, message=f"{item.input.item_id}: skipped")
            else:
                inference_items.append(item)

        model_session: ModelSession | None = None
        current_session_key = None
        skip_model_session = record.delivery_spec.bit_depth == 16
        pause_request = _requested_pause(pause) if inference_items else None
        session_loads: list[str] = []
        planned_model_path = Path(str(intent["model_path"])) if intent.get("model_path") else None
        record.model_session.setdefault("item_runtimes", {})
        try:
            _check_cancellation(cancellation)
            if inference_items and pause_request is None:
                if skip_model_session:
                    record.model_session.update(
                        {
                            "session_id": None,
                            "load_seconds": 0.0,
                            "reuse_count": 0,
                            "unload_seconds": 0.0,
                            "reproducibility_status": "qualified",
                            "runtime": {
                                "status": "verified",
                                "requested": {
                                    "provider": "auto",
                                    "device": record.device,
                                    "dtype": record.dtype,
                                },
                                "resolved": {
                                    "runtime_id": "pillow-lanczos",
                                    "framework": "Pillow",
                                    "execution": "in-process",
                                    "provider": "pillow-cpu",
                                    "device": record.device,
                                    "dtype": record.dtype,
                                    "conversion": {"mode": "none"},
                                    "cache": {"mode": "none"},
                                },
                                "reasons": [
                                    "native16 Lanczos does not load a shared model session"
                                ],
                                "fallbacks": [],
                            },
                        }
                    )
                    _write_batch(batch_directory, record)
                _check_cancellation(cancellation)
                pause_request = _requested_pause(pause)

            for item in inference_items:
                if pause_request is not None:
                    break
                item_session = None
                item_parameters = item.execution.parameters
                item_model_path = (
                    planned_model_path if item.execution.model_id == record.model_id else None
                )
                if not skip_model_session:
                    key = model_session_key(
                        model_id=item.execution.model_id,
                        device=record.device,
                        dtype=record.dtype,
                        seed=record.seed,
                        parameters=item.execution.parameters,
                        model_path=item_model_path,
                        model_path_sha256=None,
                    )
                    if model_session is None or current_session_key != key:
                        if model_session is not None:
                            model_session.close()
                            record.model_session["unload_seconds"] = model_session.unload_seconds
                            model_session = None
                            current_session_key = None
                        try:
                            model_session = self.orchestrator.open_session(
                                model_id=item.execution.model_id,
                                session_directory=batch_directory
                                / (
                                    f"model-session-{item.input.item_id}-"
                                    f"{len(journal.record.attempts)}"
                                ),
                                device=record.device,
                                dtype=record.dtype,
                                seed=record.seed,
                                parameters=item.execution.parameters,
                                model_path=item_model_path,
                                cancellation=cancellation,
                            )
                        except (OSError, ValueError, RuntimeError) as exc:
                            item.status = BatchItemStatus.FAILED
                            item.error = f"{type(exc).__name__}: {exc}"
                            _append_attempt(item, status="failed", error=item.error)
                            completed += 1
                            _write_batch(batch_directory, record)
                            tracker.update(
                                completed,
                                message=f"{item.input.item_id}: failed",
                            )
                            continue
                        current_session_key = key
                        session_loads.append(item.execution.model_id)
                        if (
                            item.execution.model_id == record.model_id
                            and record.actual_dtype is None
                        ):
                            record.actual_dtype = model_session.actual_dtype
                        record.model_session.update(
                            {
                                "session_id": model_session.session_id,
                                "load_seconds": model_session.load_seconds,
                                "reuse_count": model_session.reuse_count,
                                "unload_seconds": 0.0,
                                "reproducibility_status": model_session.reproducibility_status,
                                "runtime": model_session.runtime.model_dump(mode="json"),
                                "runtime_cache": model_session.runtime_cache.model_dump(
                                    mode="json"
                                ),
                                "session_loads": list(session_loads),
                            }
                        )
                        _write_batch(batch_directory, record)
                    item_session = model_session
                    item_model_path = model_session.model_path
                    record.model_session["item_runtimes"][item.input.item_id] = (
                        model_session.runtime.model_dump(mode="json")
                    )
                _check_cancellation(cancellation)
                pause_request = _requested_pause(pause)
                if pause_request is not None:
                    break
                item.status = BatchItemStatus.RUNNING
                item.error = None
                _write_batch(batch_directory, record)
                run_directory: Path | None = None
                run_record: RunRecord | None = None
                try:
                    run_record, run_directory = self.orchestrator.run(
                        model_id=item.execution.model_id,
                        source_path=Path(item.input.source_path),
                        output_root=batch_directory / "runs",
                        scale=(
                            item.execution.geometry_request.scale
                            if item.execution.geometry_request.mode is GeometryMode.SCALE
                            else None
                        ),
                        target_width=(
                            None
                            if item.execution.geometry_request.mode is GeometryMode.SCALE
                            else item.input.target_width
                        ),
                        target_height=(
                            None
                            if item.execution.geometry_request.mode is GeometryMode.SCALE
                            else item.input.target_height
                        ),
                        device=record.device,
                        dtype=record.dtype,
                        seed=record.seed,
                        parameters=item_parameters,
                        model_path=item_model_path,
                        context={
                            "batch_id": record.batch_id,
                            "batch_item_id": item.input.item_id,
                            "batch_plan_hash": record.plan_hash,
                            "batch_item_execution_sha256": item.execution.identity_sha256,
                            "batch_job_fingerprint": job_fingerprint.value,
                            "recipe_id": recipe.recipe_id,
                            "recipe_hash": recipe.recipe_hash,
                        },
                        generate_report=False,
                        model_session=item_session,
                        progress=_item_progress(progress, item.input.item_id),
                        cancellation=cancellation,
                        prepare_hook=lambda prepared_record, prepared_directory: (
                            attach_recipe_artifacts(
                                record=prepared_record,
                                run_directory=prepared_directory,
                                recipe=recipe,
                            )
                        ),
                    )
                    canonical = run_directory / run_record.artifacts["output"]
                    canonical_hash = sha256_file(canonical)
                    item.run_id = run_record.run_id
                    item.run_directory = run_directory.relative_to(batch_directory).as_posix()
                    item.canonical_output = canonical.relative_to(batch_directory).as_posix()
                    item.canonical_output_sha256 = canonical_hash
                    _write_batch(batch_directory, record)
                    destination = Path(item.input.destination)
                    _ensure_destination_available(
                        destination,
                        delivery_root=output_directory,
                        conflict_action=(
                            "overwrite"
                            if any(attempt.status == "invalidated" for attempt in item.attempts)
                            else item.input.conflict_action
                        ),
                    )
                    delivery = encode_delivery_atomic(
                        canonical,
                        destination,
                        item.execution.delivery_spec,
                        resolution_ppi=(
                            item.execution.geometry_request.ppi
                            if item.execution.geometry_request.mode is GeometryMode.PHYSICAL
                            else None
                        ),
                        source_gain_map=item.input.source_gain_map,
                    )
                    item.status = BatchItemStatus.SUCCEEDED
                    item.executed_identity_sha256 = item.execution.identity_sha256
                    item.delivered_output = str(destination)
                    item.delivered_output_sha256 = delivery.sha256
                    item.delivery = delivery
                    item.error = None
                    _append_attempt(item, status="succeeded")
                except JobInterrupted:
                    item.status = BatchItemStatus.PENDING
                    item.error = None
                    _append_attempt(
                        item,
                        status="interrupted",
                        run_record=run_record,
                        run_directory=run_directory,
                        error="batch execution interrupted",
                    )
                    raise
                except RunExecutionError as exc:
                    item.status = BatchItemStatus.FAILED
                    item.run_directory = exc.run_directory.relative_to(batch_directory).as_posix()
                    item.error = str(exc)
                    _append_attempt(item, status="failed", error=item.error)
                except (OSError, ValueError, RuntimeError) as exc:
                    item.status = BatchItemStatus.FAILED
                    item.error = f"{type(exc).__name__}: {exc}"
                    if run_record is not None and run_directory is not None:
                        item.run_id = run_record.run_id
                        item.run_directory = run_directory.relative_to(batch_directory).as_posix()
                        canonical = run_directory / run_record.artifacts["output"]
                        item.canonical_output = canonical.relative_to(batch_directory).as_posix()
                        item.canonical_output_sha256 = sha256_file(canonical)
                    _append_attempt(item, status="failed", error=item.error)
                completed += 1
                record.model_session["reuse_count"] = (
                    model_session.reuse_count if model_session is not None else 0
                )
                _write_batch(batch_directory, record)
                tracker.update(completed, message=f"{item.input.item_id}: {item.status.value}")
                _check_cancellation(cancellation)
                if item.status is BatchItemStatus.FAILED and not bool(
                    intent.get("continue_on_error", True)
                ):
                    if retry > 0:
                        break
                    raise RuntimeError(item.error or "batch item failed")
                if _batch_has_pauseable_work(record, retry=retry):
                    pause_request = _requested_pause(pause)
                    if pause_request is not None:
                        break
        except JobInterrupted as exc:
            exc.details.setdefault("batch_directory", str(batch_directory))
            exc.details.setdefault("batch_id", record.batch_id)
            record.error = f"{type(exc).__name__}: {exc}"
            _write_batch(batch_directory, record)
            if journal.record.state is JobState.RUNNING:
                with suppress(Exception):
                    journal.interrupt(
                        reason=str(exc),
                        details={
                            "batch_id": record.batch_id,
                            "completed": sum(
                                item.status in {BatchItemStatus.SUCCEEDED, BatchItemStatus.SKIPPED}
                                for item in record.items
                            ),
                        },
                    )
            raise
        except Exception as exc:
            record.error = f"{type(exc).__name__}: {exc}"
            _write_batch(batch_directory, record)
            if journal.record.state is JobState.RUNNING:
                with suppress(Exception):
                    journal.fail(exc, code="batch.execution", retryable=True)
            raise
        finally:
            if model_session is not None:
                try:
                    model_session.close()
                except Exception as exc:
                    record.error = f"{type(exc).__name__}: {exc}"
                    if journal.record.state is JobState.RUNNING:
                        with suppress(Exception):
                            journal.fail(exc, code="batch.worker-close", retryable=True)
                    raise
                finally:
                    record.model_session["reuse_count"] = model_session.reuse_count
                    record.model_session["unload_seconds"] = model_session.unload_seconds
                    record.model_session["session_loads"] = list(session_loads)
                    _write_batch(batch_directory, record)

        if pause_request is None and _batch_has_pauseable_work(record, retry=retry):
            pause_request = _requested_pause(pause)
        if pause_request is not None:
            _pause_batch(
                batch_directory,
                record,
                journal,
                tracker,
                pause_request,
            )
            return record, batch_directory

        try:
            _finalize_batch(batch_directory, record, journal, tracker, cancellation)
        except JobInterrupted as exc:
            exc.details.setdefault("batch_directory", str(batch_directory))
            exc.details.setdefault("batch_id", record.batch_id)
            record.completed_at = None
            record.error = f"{type(exc).__name__}: {exc}"
            _write_batch(batch_directory, record)
            if journal.record.state is JobState.RUNNING:
                with suppress(Exception):
                    journal.interrupt(
                        reason=str(exc),
                        details={"batch_id": record.batch_id, "phase": "finalize"},
                    )
            raise
        except Exception as exc:
            record.error = f"{type(exc).__name__}: {exc}"
            _write_batch(batch_directory, record)
            if journal.record.state is JobState.RUNNING:
                with suppress(Exception):
                    journal.fail(exc, code="batch.finalize", retryable=True)
            raise
        failed = any(item.status is BatchItemStatus.FAILED for item in record.items)
        if failed and retry > 0:
            return self.run(
                plan=plan,
                job_fingerprint=job_fingerprint,
                progress=progress,
                cancellation=cancellation,
                pause=pause,
                resume_batch=batch_directory,
                rerun_failed=True,
                rerun_items=rerun_items,
                retry=retry - 1,
            )
        return record, batch_directory


def _validate_planned_sources(intent: dict[str, Any]) -> None:
    inputs = intent.get("inputs")
    if not isinstance(inputs, list) or not inputs:
        raise ValueError("batch plan contains no inputs")
    for raw in inputs:
        item = BatchInputRecord.model_validate(raw)
        source = Path(item.source_path)
        if (
            source.is_symlink()
            or not source.is_file()
            or source.resolve(strict=True) != source.absolute()
        ):
            raise ValueError(f"batch source is missing or unsafe: {source}")
        if sha256_file(source) != item.source_sha256:
            raise ValueError(f"batch source SHA-256 changed: {source}")


def _prepare_items_for_attempt(
    record: BatchRecord,
    *,
    batch_directory: Path,
    delivery_root: Path,
    rerun_failed: bool,
    rerun_items: set[str] | None,
) -> list[BatchItemRecord]:
    selected = set(rerun_items or ())
    known = {item.input.item_id for item in record.items}
    unknown = selected - known
    if unknown:
        raise ValueError(f"unknown batch item ids requested for retry: {sorted(unknown)}")
    non_failed = {
        item.input.item_id
        for item in record.items
        if item.input.item_id in selected and item.status is not BatchItemStatus.FAILED
    }
    if non_failed:
        raise ValueError(f"only failed batch items can be retried explicitly: {sorted(non_failed)}")
    pending: list[BatchItemRecord] = []
    for item in record.items:
        if item.status is BatchItemStatus.SUCCEEDED:
            invalid = _stale_execution_identity(item) or _invalid_success(item, batch_directory)
            if invalid is None:
                continue
            _append_attempt(item, status="invalidated", error=invalid)
            _reset_item(item)
            pending.append(item)
        elif item.status is BatchItemStatus.FAILED:
            if rerun_failed or item.input.item_id in selected:
                _reset_item(item)
                pending.append(item)
        elif item.status is BatchItemStatus.SKIPPED:
            continue
        else:
            if item.status is BatchItemStatus.RUNNING:
                if _recover_running_delivery(
                    item,
                    batch_directory=batch_directory,
                    delivery_root=delivery_root,
                ):
                    continue
                _append_attempt(
                    item,
                    status="interrupted",
                    error="previous process stopped while item was running",
                )
                _reset_item(item)
            pending.append(item)
    return pending


def _stale_execution_identity(item: BatchItemRecord) -> str | None:
    if (
        item.executed_identity_sha256 is not None
        and item.executed_identity_sha256 != item.execution.identity_sha256
    ):
        return "item execution identity changed"
    return None


def _item_progress(
    progress: ProgressCallback | None,
    item_id: str,
) -> ProgressCallback | None:
    if progress is None:
        return None

    def report(update: ProgressUpdate) -> None:
        message = update.message or ""
        progress(update.model_copy(update={"message": f"[{item_id}] {message}".rstrip()}))

    return report


def _recover_running_delivery(
    item: BatchItemRecord,
    *,
    batch_directory: Path,
    delivery_root: Path,
) -> bool:
    """Finish the durable publish window without repeating inference after a hard crash."""
    if (
        not item.run_id
        or not item.run_directory
        or not item.canonical_output
        or not item.canonical_output_sha256
    ):
        return False
    run_directory = (batch_directory / item.run_directory).resolve()
    canonical = (batch_directory / item.canonical_output).resolve()
    try:
        run_directory.relative_to(batch_directory.resolve())
        canonical.relative_to(run_directory)
        run = RunRecord.model_validate_json(
            (run_directory / "run.json").read_text(encoding="utf-8")
        )
    except (OSError, ValueError):
        return False
    if (
        run.status is not RunStatus.SUCCEEDED
        or run.run_id != item.run_id
        or not canonical.is_file()
        or sha256_file(canonical) != item.canonical_output_sha256
    ):
        return False
    destination = Path(item.input.destination)
    if destination.exists() or destination.is_symlink():
        if destination.is_symlink() or not _delivery_is_confined(destination, delivery_root):
            return False
        delivery = recover_matching_delivery(
            canonical,
            destination,
            item.execution.delivery_spec,
            resolution_ppi=(
                item.execution.geometry_request.ppi
                if item.execution.geometry_request.mode is GeometryMode.PHYSICAL
                else None
            ),
            source_gain_map=item.input.source_gain_map,
        )
        if delivery is None:
            return False
    else:
        _ensure_destination_available(
            destination,
            delivery_root=delivery_root,
            conflict_action=item.input.conflict_action,
        )
        delivery = encode_delivery_atomic(
            canonical,
            destination,
            item.execution.delivery_spec,
            resolution_ppi=(
                item.execution.geometry_request.ppi
                if item.execution.geometry_request.mode is GeometryMode.PHYSICAL
                else None
            ),
            source_gain_map=item.input.source_gain_map,
        )
    item.status = BatchItemStatus.SUCCEEDED
    item.executed_identity_sha256 = item.execution.identity_sha256
    item.delivered_output = str(destination)
    item.delivered_output_sha256 = delivery.sha256
    item.delivery = delivery
    item.error = None
    _append_attempt(item, status="succeeded")
    return True


def _invalid_success(item: BatchItemRecord, batch_directory: Path) -> str | None:
    if (
        not item.run_directory
        or not item.canonical_output
        or not item.delivered_output
        or item.delivery is None
    ):
        return "successful item has incomplete output paths"
    run_directory = (batch_directory / item.run_directory).resolve()
    canonical = (batch_directory / item.canonical_output).resolve()
    try:
        run_directory.relative_to(batch_directory.resolve())
        canonical.relative_to(run_directory)
    except ValueError:
        return "successful item path escapes the batch directory"
    try:
        run = RunRecord.model_validate_json(
            (run_directory / "run.json").read_text(encoding="utf-8")
        )
    except (OSError, ValueError) as exc:
        return f"run evidence is unreadable: {exc}"
    if run.status is not RunStatus.SUCCEEDED or run.run_id != item.run_id:
        return "run evidence status or id differs"
    if not canonical.is_file() or sha256_file(canonical) != item.canonical_output_sha256:
        return "canonical output SHA-256 differs"
    delivered = Path(item.delivered_output)
    if delivered != Path(item.input.destination):
        return "delivered output differs from its frozen destination"
    if not delivered.is_file() or sha256_file(delivered) != item.delivered_output_sha256:
        return "delivered output SHA-256 differs"
    if item.delivery.path != item.delivered_output:
        return "delivery artifact path differs"
    try:
        delivered_metadata = inspect_image(delivered)
    except OSError as exc:
        return f"delivered output is unreadable: {exc}"
    if (
        delivered_metadata.width != item.delivery.width
        or delivered_metadata.height != item.delivery.height
        or delivered_metadata.mode != item.delivery.mode
        or delivered_metadata.format != item.delivery.format.value.upper()
        or delivered_metadata.icc_profile_sha256 != item.delivery.output_icc_profile_sha256
    ):
        return "delivered output metadata differs"
    return None


def _ensure_destination_available(
    destination: Path,
    *,
    delivery_root: Path,
    conflict_action: str,
) -> None:
    target = destination.expanduser().absolute()
    root = delivery_root.expanduser().resolve()
    if not _delivery_is_confined(target, root):
        raise ValueError(f"batch destination escapes its output directory: {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    if _path_below_root_has_symlink(target.parent, delivery_root):
        raise ValueError(f"batch destination traverses a symbolic link: {target}")
    occupied = target.exists() or target.is_symlink()
    if conflict_action in {"use", "rename"} and occupied:
        raise ValueError(f"batch destination became occupied after preflight: {target}")


def _delivery_is_confined(destination: Path, delivery_root: Path) -> bool:
    try:
        destination.expanduser().absolute().parent.resolve().relative_to(
            delivery_root.expanduser().resolve()
        )
    except ValueError:
        return False
    return not _path_below_root_has_symlink(destination.parent, delivery_root)


def _path_below_root_has_symlink(path: Path, root: Path) -> bool:
    current = path.absolute()
    boundary = root.absolute()
    while current != boundary and current != current.parent:
        if current.is_symlink():
            return True
        current = current.parent
    return boundary.is_symlink()


def _append_attempt(
    item: BatchItemRecord,
    *,
    status: BatchAttemptStatus,
    run_record: RunRecord | None = None,
    run_directory: Path | None = None,
    error: str | None = None,
) -> None:
    item.attempts.append(
        BatchItemAttempt(
            number=len(item.attempts) + 1,
            status=status,
            run_id=(run_record.run_id if run_record is not None else item.run_id),
            run_directory=(str(run_directory) if run_directory is not None else item.run_directory),
            output_sha256=item.canonical_output_sha256,
            error=error,
        )
    )


def _reset_item(item: BatchItemRecord) -> None:
    item.status = BatchItemStatus.PENDING
    item.executed_identity_sha256 = None
    item.run_id = None
    item.run_directory = None
    item.canonical_output = None
    item.canonical_output_sha256 = None
    item.delivered_output = None
    item.delivered_output_sha256 = None
    item.delivery = None
    item.error = None


def _finalize_batch(
    batch_directory: Path,
    record: BatchRecord,
    journal: JobJournal,
    tracker: ProgressTracker,
    cancellation: CancellationToken | None,
) -> None:
    _check_cancellation(cancellation)
    tracker.begin(
        "batch-finalize",
        total=1,
        unit="record",
        message="Publishing batch evidence",
    )
    record.completed_at = datetime.now(UTC)
    record.error = None
    _write_batch(batch_directory, record)
    outcome = {
        "batch_id": record.batch_id,
        "batch_record": "batch.json",
        "batch_record_sha256": sha256_file(batch_directory / "batch.json"),
        "succeeded": sum(item.status is BatchItemStatus.SUCCEEDED for item in record.items),
        "failed": sum(item.status is BatchItemStatus.FAILED for item in record.items),
        "skipped": sum(item.status is BatchItemStatus.SKIPPED for item in record.items),
    }
    if outcome["failed"]:
        journal.partial(outcome)
    else:
        journal.succeed(outcome)
    tracker.update(1, message="Batch evidence published")


def _check_cancellation(cancellation: CancellationToken | None) -> None:
    if cancellation is not None:
        cancellation.raise_if_requested()


def _requested_pause(pause: PauseToken | None) -> PauseRequest | None:
    return pause.request if pause is not None else None


def _batch_has_pauseable_work(record: BatchRecord, *, retry: int) -> bool:
    if any(
        item.status in {BatchItemStatus.PENDING, BatchItemStatus.RUNNING} for item in record.items
    ):
        return True
    return retry > 0 and any(item.status is BatchItemStatus.FAILED for item in record.items)


def _pause_batch(
    batch_directory: Path,
    record: BatchRecord,
    journal: JobJournal,
    tracker: ProgressTracker,
    request: PauseRequest,
) -> None:
    completed = sum(
        item.status in {BatchItemStatus.SUCCEEDED, BatchItemStatus.SKIPPED} for item in record.items
    )
    remaining = len(record.items) - completed
    details: dict[str, Any] = {
        "control": "pause",
        **request.to_details(),
        "batch_id": record.batch_id,
        "completed": completed,
        "remaining": remaining,
    }
    record.completed_at = None
    record.error = None
    record.model_session["pause"] = details
    _write_batch(batch_directory, record)
    journal.interrupt(reason=request.reason, details=details)
    tracker.begin(
        "batch-paused",
        total=len(record.items),
        unit="files",
        message="Pause recorded at a durable item boundary",
    )
    tracker.update(completed, message=f"Paused with {remaining} item(s) remaining")


def _write_batch(directory: Path, record: BatchRecord) -> None:
    sync_inherited_executions(record)
    write_json_atomic(directory / "batch.json", record.model_dump(mode="json"))


def _make_batch_id() -> str:
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    return f"{timestamp}_batch_{uuid.uuid4().hex[:8]}".lower()
