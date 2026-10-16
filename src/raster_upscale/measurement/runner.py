from __future__ import annotations

import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from raster_upscale.adapters.base import InferenceRequest, RuntimeContext
from raster_upscale.corpus.repository import load_corpus, validate_corpus_files
from raster_upscale.corpus.schema import CorpusCase
from raster_upscale.image.geometry import resolve_target_geometry
from raster_upscale.image.io import prepare_input, sha256_file
from raster_upscale.jobs.cancellation import CancellationToken, JobInterrupted
from raster_upscale.manifests.parameters import resolve_parameters
from raster_upscale.measurement.performance import build_performance_measurement
from raster_upscale.measurement.sample_journal import SampleJournal
from raster_upscale.measurement.schema import (
    PerformanceProtocolRecord,
    PerformanceSampleRecord,
    canonical_sha256,
)
from raster_upscale.measurement.session import (
    PublishedTimingRow,
    RepeatedMeasurementCaseIndex,
    RepeatedMeasurementSessionRecord,
    repeated_measurement_identity_sha256,
)
from raster_upscale.runs.orchestrator import RunOrchestrator
from raster_upscale.runs.session import ModelSession
from raster_upscale.storage import write_json_atomic


class RepeatedMeasurementError(RuntimeError):
    def __init__(self, message: str, session_directory: Path) -> None:
        super().__init__(message)
        self.session_directory = session_directory


def run_repeated_measurement(
    *,
    corpus_manifest: Path,
    model_id: str,
    output_root: Path,
    device: str,
    dtype: str,
    seed: int | None,
    parameters: dict[str, Any],
    warmup: int,
    repeats: int,
    model_path: Path | None = None,
    case_ids: list[str] | None = None,
    resume_session: Path | None = None,
    cancellation: CancellationToken | None = None,
    orchestrator: RunOrchestrator | None = None,
) -> tuple[RepeatedMeasurementSessionRecord, Path]:
    """Time first/warmup/measured adapter inferences without claiming a quality floor."""
    if warmup < 0:
        raise ValueError("warmup cannot be negative")
    if repeats < 3:
        raise ValueError("S10 warm profiles require at least 3 measured repetitions")

    manifest_path = corpus_manifest.resolve()
    corpus = load_corpus(manifest_path)
    errors = validate_corpus_files(manifest_path, corpus)
    if errors:
        raise ValueError("Corpus validation failed:\n" + "\n".join(errors))
    selected = _select_cases(corpus.cases, case_ids)
    corpus_sha256 = sha256_file(manifest_path)
    runner = orchestrator or RunOrchestrator()
    resolved_parameters = resolve_parameters(runner.manifests.get(model_id), parameters)
    protocol = PerformanceProtocolRecord(
        cuda_synchronization=_protocol_cuda_synchronization(device),
        warmup_count=warmup,
        measured_count=repeats,
    )
    identity = repeated_measurement_identity_sha256(
        model_id=model_id,
        device=device,
        requested_dtype=dtype,
        parameters=resolved_parameters,
        corpus_sha256=corpus_sha256,
        case_ids=[case.id for case in selected],
        protocol=protocol,
    )
    tile_size = _optional_int(resolved_parameters.get("tile_size"))
    tile_overlap = _optional_int(resolved_parameters.get("tile_overlap"))

    if resume_session is not None:
        session_directory = resume_session.expanduser().resolve()
        session = _load_session(session_directory)
        if session.identity_sha256 != identity:
            raise ValueError("resume session identity does not match the requested measurement")
        if session_directory.parent != output_root.expanduser().resolve():
            raise ValueError("resume session parent does not match the measurement output root")
    else:
        session_directory = output_root.expanduser().resolve() / _make_session_id(model_id)
        session_directory.mkdir(parents=True, exist_ok=False)
        session = RepeatedMeasurementSessionRecord(
            session_id=session_directory.name,
            created_at=datetime.now(timezone.utc),  # noqa: UP017
            status="running",
            identity_sha256=identity,
            model_id=model_id,
            device=device,
            requested_dtype=dtype,
            parameters=resolved_parameters,
            tile_size=tile_size,
            tile_overlap=tile_overlap,
            corpus_id=corpus.id,
            corpus_sha256=corpus_sha256,
            case_ids=[case.id for case in selected],
            protocol=protocol,
            cases=[
                RepeatedMeasurementCaseIndex(
                    case_id=case.id,
                    status="pending",
                    measurement_path=f"measurements/{case.id}.json",
                )
                for case in selected
            ],
        )
        _write_session(session_directory, session)

    pending = [case for case in selected if _case_index(session, case.id).status != "complete"]
    model_session: ModelSession | None = None
    try:
        if pending:
            _check_cancellation(cancellation)
            attempt = sum(1 for path in session_directory.glob("model-session*") if path.is_dir())
            model_session_directory = session_directory / (
                "model-session" if attempt == 0 else f"model-session-{attempt + 1}"
            )
            model_session = runner.open_session(
                model_id=model_id,
                session_directory=model_session_directory,
                device=device,
                dtype=dtype,
                seed=seed,
                parameters=resolved_parameters,
                model_path=model_path,
                cancellation=cancellation,
            )
            receipt = model_session.hardware_receipt
            session = session.model_copy(
                update={
                    "resolved_dtype": model_session.actual_dtype,
                    "parameters": model_session.parameters,
                    "hardware_receipt_sha256": (
                        receipt.receipt_sha256 if receipt is not None else None
                    ),
                    "hardware_identity_sha256": (
                        receipt.hardware_identity_sha256 if receipt is not None else None
                    ),
                    "source_identity_sha256": (
                        receipt.source_identity.source_identity_sha256
                        if receipt is not None
                        else None
                    ),
                    "driver_version": (
                        receipt.accelerator.driver_version
                        if receipt is not None and receipt.accelerator is not None
                        else None
                    ),
                    "gpu_name": (
                        receipt.accelerator.name
                        if receipt is not None and receipt.accelerator is not None
                        else None
                    ),
                    "warnings": list(
                        dict.fromkeys(
                            [
                                *session.warnings,
                                *(receipt.warnings if receipt is not None else ()),
                            ]
                        )
                    ),
                }
            )
            _write_session(session_directory, session)
            if receipt is not None:
                write_json_atomic(
                    session_directory / "hardware-receipt.json",
                    receipt.model_dump(mode="json"),
                )

        for case in pending:
            _check_cancellation(cancellation)
            try:
                measurement, output_relative = _measure_case(
                    case=case,
                    manifest_path=manifest_path,
                    session=session,
                    session_directory=session_directory,
                    model_session=model_session,
                    protocol=protocol,
                    cancellation=cancellation,
                )
                write_json_atomic(
                    session_directory / f"measurements/{case.id}.json",
                    measurement.model_dump(mode="json"),
                )
                session = _replace_case(
                    session,
                    RepeatedMeasurementCaseIndex(
                        case_id=case.id,
                        status="complete",
                        measurement_path=f"measurements/{case.id}.json",
                        output_path=output_relative,
                    ),
                    published=_published_row(session, measurement, case.id),
                )
            except JobInterrupted:
                raise
            except Exception as exc:
                session = _replace_case(
                    session,
                    RepeatedMeasurementCaseIndex(
                        case_id=case.id,
                        status="failed",
                        measurement_path=f"measurements/{case.id}.json",
                        error=f"{type(exc).__name__}: {exc}",
                    ),
                )
                _write_session(session_directory, session)
                raise RepeatedMeasurementError(str(exc), session_directory) from exc
            _write_session(session_directory, session)
    finally:
        if model_session is not None:
            model_session.close()

    statuses = {item.status for item in session.cases}
    if statuses == {"complete"}:
        final_status = "succeeded"
    elif "complete" in statuses:
        final_status = "partial"
    else:
        final_status = "failed"
    session = session.model_copy(
        update={
            "status": final_status,
            "completed_at": datetime.now(timezone.utc),  # noqa: UP017
            "reasons": _session_reasons(session),
        }
    )
    _write_session(session_directory, session)
    return session, session_directory


def _measure_case(
    *,
    case: CorpusCase,
    manifest_path: Path,
    session: RepeatedMeasurementSessionRecord,
    session_directory: Path,
    model_session: ModelSession | None,
    protocol: PerformanceProtocolRecord,
    cancellation: CancellationToken | None,
) -> tuple[Any, str]:
    if model_session is None:
        raise RuntimeError("model session is required to measure a pending case")
    case_directory = session_directory / "outputs" / case.id
    scratch_directory = case_directory / "scratch"
    case_directory.mkdir(parents=True, exist_ok=True)
    scratch_directory.mkdir(parents=True, exist_ok=True)
    prepared = prepare_input(
        case.resolve_input(manifest_path),
        case_directory / "input.png",
    )
    geometry = resolve_target_geometry(
        prepared.metadata.width,
        prepared.metadata.height,
        target_width=case.reference_width,
        target_height=case.reference_height,
    )
    runtime = RuntimeContext(
        device=model_session.device,
        dtype=model_session.dtype,
        run_directory=case_directory,
        cache_directory=model_session.runtime_cache_directory,
        cancellation=cancellation,
    )
    samples: list[PerformanceSampleRecord] = []
    canonical_output = case_directory / "output.png"
    phases: list[tuple[str, int]] = [("first", 0)]
    phases.extend(("warmup", index) for index in range(protocol.warmup_count))
    phases.extend(("measured", index) for index in range(protocol.measured_count))
    first_hash: str | None = None
    journal = SampleJournal(
        model_session.directory / "sample-journals" / f"{case.id}.json",
        {
            "session_id": session.session_id,
            "model_session_id": model_session.session_id,
            "case_id": case.id,
            "measurement_identity_sha256": session.identity_sha256,
            "hardware_receipt_sha256": session.hardware_receipt_sha256,
            "source_identity_sha256": session.source_identity_sha256,
            "corpus_sha256": session.corpus_sha256,
            "model_id": session.model_id,
            "device": session.device,
            "resolved_dtype": session.resolved_dtype,
            "seed": model_session.seed,
            "parameters": model_session.parameters,
            "input_sha256": prepared.metadata.sha256,
            "input_size": [prepared.metadata.width, prepared.metadata.height],
            "output_size": [geometry.target_width, geometry.target_height],
            "load_seconds": model_session.load_seconds,
            "protocol": protocol.model_dump(mode="json"),
            "expected_samples": len(phases),
        },
    )
    try:
        for phase, index in phases:
            _check_cancellation(cancellation)
            output_path = (
                canonical_output if phase == "first" else scratch_directory / f"{phase}-{index}.png"
            )
            sample = _time_inference(
                model_session=model_session,
                runtime=runtime,
                input_path=prepared.path,
                output_path=output_path,
                geometry=geometry,
                protocol=protocol,
                phase=phase,
                index=index,
                journal=journal,
            )
            if phase == "first":
                first_hash = sample.output_sha256
            samples.append(sample)
            if phase != "first":
                output_path.unlink(missing_ok=True)
    except BaseException as exc:
        journal.finish(
            "interrupted"
            if isinstance(exc, (JobInterrupted, KeyboardInterrupt, SystemExit))
            else "failed",
            exc,
        )
        raise
    journal.finish("samples_complete")

    receipt = model_session.hardware_receipt
    if receipt is None:
        raise ValueError("execution hardware receipt is required for a performance measurement")
    measurement = build_performance_measurement(
        measurement_id=f"{session.session_id}-{case.id}",
        receipt=receipt,
        model_id=session.model_id,
        input_sha256=prepared.metadata.sha256,
        input_width=prepared.metadata.width,
        input_height=prepared.metadata.height,
        output_width=geometry.target_width,
        output_height=geometry.target_height,
        load_seconds=model_session.load_seconds,
        protocol=protocol,
        samples=samples,
        runtime_cache=model_session.runtime_cache,
        tile_size=session.tile_size,
        tile_overlap=session.tile_overlap,
    )
    mismatched = [
        sample
        for sample in samples
        if sample.phase != "first"
        and sample.output_sha256 is not None
        and sample.output_sha256 != first_hash
    ]
    if mismatched:
        measurement = measurement.model_copy(
            update={
                "warnings": [
                    *measurement.warnings,
                    "repeated inferences produced a different output hash than the first sample",
                ]
            }
        )
    journal.finish("complete")
    return measurement, "outputs/" + case.id + "/output.png"


def _time_inference(
    *,
    model_session: ModelSession,
    runtime: RuntimeContext,
    input_path: Path,
    output_path: Path,
    geometry: Any,
    protocol: PerformanceProtocolRecord,
    phase: str,
    index: int,
    journal: SampleJournal,
) -> PerformanceSampleRecord:
    _synchronize_cuda(protocol)
    started = time.perf_counter()
    result = model_session.adapter.infer(
        model_session.loaded_model,
        model_session.manifest,
        runtime,
        InferenceRequest(
            input_path=input_path,
            output_path=output_path,
            geometry=geometry,
            seed=model_session.seed,
            parameters=model_session.parameters,
            model_path=model_session.model_path,
        ),
    )
    _synchronize_cuda(protocol)
    elapsed = time.perf_counter() - started
    if elapsed <= 0:
        raise ValueError("inference timer could not resolve a positive duration")
    allocated = result.metrics.get("gpu_peak_memory_bytes")
    sample = PerformanceSampleRecord(
        phase=phase,  # type: ignore[arg-type]
        index=index,
        infer_seconds=elapsed,
        output_sha256=sha256_file(result.output_path),
        allocated_memory_bytes=int(allocated) if allocated is not None else None,
    )
    journal.append(sample, dict(result.metrics))
    return sample


def _published_row(
    session: RepeatedMeasurementSessionRecord,
    measurement: Any,
    case_id: str,
) -> PublishedTimingRow:
    if measurement.summary is None:
        raise ValueError("complete measurement is missing a timing summary")
    return PublishedTimingRow(
        case_id=case_id,
        model_id=measurement.model_id,
        driver_version=session.driver_version,
        resolved_dtype=measurement.resolved_dtype,
        tile_size=measurement.tile_size,
        tile_overlap=measurement.tile_overlap,
        input_width=measurement.input_width,
        input_height=measurement.input_height,
        output_width=measurement.output_width,
        output_height=measurement.output_height,
        warmup_count=measurement.protocol.warmup_count,
        measured_count=measurement.protocol.measured_count,
        warm_p50_seconds=measurement.summary.warm_p50_seconds,
        warm_p95_seconds=measurement.summary.warm_p95_seconds,
        output_megapixels_per_second_at_p50_latency=(
            measurement.summary.output_megapixels_per_second_at_p50_latency
        ),
        qualification_status=measurement.qualification.status.value,
        qualification_reasons=list(measurement.qualification.reasons),
        measurement_sha256=canonical_sha256(measurement.model_dump(mode="json")),
    )


def _replace_case(
    session: RepeatedMeasurementSessionRecord,
    updated: RepeatedMeasurementCaseIndex,
    published: PublishedTimingRow | None = None,
) -> RepeatedMeasurementSessionRecord:
    cases = [updated if item.case_id == updated.case_id else item for item in session.cases]
    timings = [row for row in session.published_timings if row.case_id != updated.case_id]
    if published is not None:
        timings.append(published)
        timings.sort(key=lambda row: session.case_ids.index(row.case_id))
    return session.model_copy(update={"cases": cases, "published_timings": timings})


def _session_reasons(session: RepeatedMeasurementSessionRecord) -> list[str]:
    reasons = [
        f"{item.case_id}: {item.error}"
        for item in session.cases
        if item.status == "failed" and item.error
    ]
    if any(row.qualification_status != "qualified" for row in session.published_timings):
        reasons.append("session contains measurements that are not s10-warm-v1 qualified")
    return list(dict.fromkeys(reasons))


def _select_cases(cases: list[CorpusCase], case_ids: list[str] | None) -> list[CorpusCase]:
    if not case_ids:
        if not cases:
            raise ValueError("corpus contains no cases")
        return list(cases)
    available = {case.id: case for case in cases}
    missing = [case_id for case_id in case_ids if case_id not in available]
    if missing:
        raise ValueError("Unknown corpus case id(s): " + ", ".join(missing))
    return [available[case_id] for case_id in case_ids]


def _load_session(session_directory: Path) -> RepeatedMeasurementSessionRecord:
    path = session_directory / "session.json"
    if not path.is_file():
        raise ValueError(f"resume session is missing session.json: {session_directory}")
    return RepeatedMeasurementSessionRecord.model_validate_json(path.read_text(encoding="utf-8"))


def _write_session(
    session_directory: Path,
    session: RepeatedMeasurementSessionRecord,
) -> None:
    write_json_atomic(session_directory / "session.json", session.model_dump(mode="json"))
    write_json_atomic(
        session_directory / "machine-summary.json",
        session.model_dump(mode="json"),
    )


def _case_index(
    session: RepeatedMeasurementSessionRecord,
    case_id: str,
) -> RepeatedMeasurementCaseIndex:
    for item in session.cases:
        if item.case_id == case_id:
            return item
    raise ValueError(f"case {case_id!r} is not part of this measurement session")


def _protocol_cuda_synchronization(
    device: str,
) -> Literal["before-and-after", "not-applicable"]:
    if device == "cuda" or device.startswith("cuda:"):
        return "before-and-after"
    return "not-applicable"


def _synchronize_cuda(protocol: PerformanceProtocolRecord) -> None:
    if protocol.cuda_synchronization != "before-and-after":
        return
    try:
        import torch
    except ImportError as exc:
        raise RuntimeError("CUDA timings require torch.cuda.synchronize") from exc
    if not torch.cuda.is_available():
        raise RuntimeError("CUDA timings require an available CUDA device")
    torch.cuda.synchronize()


def _optional_int(value: Any) -> int | None:
    if value is None:
        return None
    return int(value)


def _make_session_id(model_id: str) -> str:
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")  # noqa: UP017
    safe_model = re.sub(r"[^a-zA-Z0-9-]+", "-", model_id).strip("-").lower()
    return f"{timestamp}_{safe_model}_{uuid.uuid4().hex[:8]}"


def _check_cancellation(cancellation: CancellationToken | None) -> None:
    if cancellation is not None:
        cancellation.raise_if_requested()
