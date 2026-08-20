from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import tempfile
from contextlib import suppress
from datetime import UTC, datetime
from importlib import resources
from pathlib import Path
from typing import Any

from jinja2 import Environment, select_autoescape
from PIL import Image
from pydantic import BaseModel, ConfigDict

from raster_upscale.benchmark.schema import (
    BenchmarkSessionRecord,
    CaseBenchmarkRecord,
    CaseBenchmarkStatus,
)
from raster_upscale.comparison.schema import (
    ComparisonWorkspaceRecord,
    ScalarMetric,
    WorkspaceAsset,
    WorkspaceCandidate,
    WorkspaceCandidateView,
    WorkspaceCase,
    WorkspaceRoi,
)
from raster_upscale.conflicts import ConflictAction, ConflictPolicy, resolve_destination
from raster_upscale.image.io import sha256_file
from raster_upscale.postprocess.diagnostics import load_postprocess_diagnostics
from raster_upscale.runs.schema import RunRecord, RunStatus
from raster_upscale.storage import write_json_atomic, write_text_atomic


class WorkspaceError(ValueError):
    """Raised when sessions cannot form an honest comparison workspace."""


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class WorkspacePlan(StrictModel):
    destination: Path
    conflict_action: ConflictAction
    source_sessions: list[Path]
    selected_families: list[str]
    selected_cases: list[str]
    shared_case_count: int


class WorkspaceBuildResult(StrictModel):
    dry_run: bool
    skipped: bool
    destination: Path
    plan: WorkspacePlan
    workspace: ComparisonWorkspaceRecord | None = None


class _LoadedSession:
    def __init__(self, directory: Path, record: BenchmarkSessionRecord) -> None:
        self.directory = directory
        self.record = record
        self.session_sha256 = sha256_file(directory / "session.json")
        self.results = {
            result.case_id: result
            for result in record.results
            if result.status is CaseBenchmarkStatus.SUCCEEDED and result.run_directory
        }


class ComparisonWorkspaceService:
    """Build a portable, non-ranking comparison surface from benchmark evidence."""

    def create(
        self,
        *,
        session_directories: list[Path],
        output: Path,
        on_conflict: ConflictPolicy = ConflictPolicy.FAIL,
        families: list[str] | None = None,
        case_ids: list[str] | None = None,
        dry_run: bool = False,
    ) -> WorkspaceBuildResult:
        if not 2 <= len(session_directories) <= 4:
            raise WorkspaceError("Comparison workspaces require two to four sessions")
        if len({str(path.expanduser().absolute()) for path in session_directories}) != len(
            session_directories
        ):
            raise WorkspaceError("Each comparison session must be unique")

        resolution = resolve_destination(output, policy=on_conflict)
        destination = resolution.destination.expanduser().absolute()
        loaded = [_load_session(path) for path in session_directories]
        _validate_sessions(loaded)
        selected = _select_cases(loaded, families=families, case_ids=case_ids)
        plan = WorkspacePlan(
            destination=destination,
            conflict_action=resolution.action,
            source_sessions=[session.directory for session in loaded],
            selected_families=sorted(set(families or [])),
            selected_cases=selected,
            shared_case_count=len(selected),
        )
        if resolution.skipped or dry_run:
            return WorkspaceBuildResult(
                dry_run=dry_run,
                skipped=resolution.skipped,
                destination=destination,
                plan=plan,
            )

        destination.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(
            prefix=f".{destination.name}.building-",
            dir=destination.parent,
        ) as temporary:
            staging = Path(temporary) / "workspace"
            staging.mkdir()
            workspace = _build_workspace(staging, loaded, selected)
            _publish_directory(
                staging,
                destination,
                overwrite=resolution.action is ConflictAction.OVERWRITE,
            )
        return WorkspaceBuildResult(
            dry_run=False,
            skipped=False,
            destination=destination,
            plan=plan,
            workspace=workspace,
        )


def _load_session(path: Path) -> _LoadedSession:
    requested = path.expanduser().absolute()
    if requested.is_symlink():
        raise WorkspaceError(f"Session directory must not be a symlink: {requested}")
    directory = requested.resolve()
    if not directory.is_dir():
        raise WorkspaceError(f"Session must be a regular directory: {directory}")
    manifest = _safe_regular_file(directory, "session.json")
    try:
        record = BenchmarkSessionRecord.model_validate_json(
            manifest.read_text(encoding="utf-8")
        )
    except (OSError, ValueError) as exc:
        raise WorkspaceError(f"Invalid benchmark session {manifest}: {exc}") from exc
    return _LoadedSession(directory, record)


def _validate_sessions(sessions: list[_LoadedSession]) -> None:
    corpus_hashes = {session.record.corpus_sha256 for session in sessions}
    if len(corpus_hashes) != 1:
        raise WorkspaceError("All sessions must use the same corpus SHA-256")
    session_ids = [session.record.session_id for session in sessions]
    if len(set(session_ids)) != len(session_ids):
        raise WorkspaceError("Benchmark session ids must be unique")


def _select_cases(
    sessions: list[_LoadedSession],
    *,
    families: list[str] | None,
    case_ids: list[str] | None,
) -> list[str]:
    common = set(sessions[0].results)
    for session in sessions[1:]:
        common.intersection_update(session.results)
    if case_ids:
        missing = sorted(set(case_ids) - common)
        if missing:
            raise WorkspaceError(
                "Requested cases are not successful in every session: " + ", ".join(missing)
            )
        common.intersection_update(case_ids)
    if families:
        wanted = set(families)
        common = {
            case_id
            for case_id in common
            if sessions[0].results[case_id].family in wanted
        }
    selected = sorted(common)
    if not selected:
        raise WorkspaceError("No successful comparable cases remain after filtering")
    return selected


def _build_workspace(
    destination: Path,
    sessions: list[_LoadedSession],
    selected_cases: list[str],
) -> ComparisonWorkspaceRecord:
    candidates = _candidate_records(sessions)
    warnings: list[str] = []
    cross_device = len({candidate.device for candidate in candidates}) > 1
    if cross_device:
        warnings.append(
            "Cross-device workspace: performance timings are omitted. Compare output quality "
            "only; latency and memory remain separate per-host profiles."
        )
    cases = [
        _build_case(
            destination,
            case_id,
            sessions,
            candidates,
            warnings,
            include_performance_metrics=not cross_device,
        )
        for case_id in selected_cases
    ]
    metric_ids = sorted(
        {
            metric
            for case in cases
            for view in case.candidates
            for metric in view.metrics
        }
    )
    identity = {
        "sessions": [candidate.session_sha256 for candidate in candidates],
        "cases": selected_cases,
        "contract": 2,
    }
    digest = hashlib.sha256(
        json.dumps(identity, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    workspace = ComparisonWorkspaceRecord(
        workspace_id=f"workspace-{digest[:16]}",
        created_at=datetime.now(UTC),
        source_corpus_sha256=sessions[0].record.corpus_sha256,
        candidates=candidates,
        cases=cases,
        metric_ids=metric_ids,
        warnings=warnings,
        artifacts={"viewer": "index.html", "manifest": "workspace.json"},
    )
    write_json_atomic(destination / "workspace.json", workspace.model_dump(mode="json"))
    _write_viewer(destination, workspace)
    return workspace


def _candidate_records(sessions: list[_LoadedSession]) -> list[WorkspaceCandidate]:
    counts: dict[str, int] = {}
    for session in sessions:
        model_id = session.record.model_id
        counts[model_id] = counts.get(model_id, 0) + 1
    records: list[WorkspaceCandidate] = []
    for index, session in enumerate(sessions, start=1):
        record = session.record
        label = record.model_id
        if counts[record.model_id] > 1:
            label = f"{record.model_id}@{record.session_id[-8:]}"
        records.append(
            WorkspaceCandidate(
                candidate_id=f"candidate-{index}",
                label=label,
                session_id=record.session_id,
                session_sha256=session.session_sha256,
                model_id=record.model_id,
                parameters=record.parameters,
                device=record.device,
                requested_dtype=record.requested_dtype or record.dtype,
                actual_dtype=record.actual_dtype,
                precision_status=record.precision_status,
                reproducibility_status=record.reproducibility_status,
            )
        )
    return records


def _build_case(
    destination: Path,
    case_id: str,
    sessions: list[_LoadedSession],
    candidates: list[WorkspaceCandidate],
    warnings: list[str],
    *,
    include_performance_metrics: bool,
) -> WorkspaceCase:
    loaded_runs = [
        _load_case_run(session, session.results[case_id]) for session in sessions
    ]
    families = {result.family for result, _, _ in loaded_runs}
    if len(families) != 1:
        raise WorkspaceError(f"Case {case_id!r} has inconsistent family labels")

    safe_case_id = _safe_id(case_id)
    case_directory = destination / "assets" / safe_case_id
    case_directory.mkdir(parents=True)

    input_paths = [
        _artifact_path(directory, run, "input_normalized")
        for _, directory, run in loaded_runs
    ]
    _require_same_hash(case_id, "original input", input_paths)
    original = _copy_asset(input_paths[0], case_directory / "original.png", destination)

    reference: WorkspaceAsset | None = None
    reference_paths: list[Path] = []
    for _, directory, run in loaded_runs:
        if "reference_normalized" in run.artifacts:
            reference_paths.append(_artifact_path(directory, run, "reference_normalized"))
    if len(reference_paths) == len(loaded_runs):
        _require_same_hash(case_id, "reference", reference_paths)
        reference = _copy_asset(
            reference_paths[0], case_directory / "reference.png", destination
        )
    elif reference_paths:
        warnings.append(
            f"Case {case_id}: reference omitted because it is not present in every session"
        )

    output_dimensions: set[tuple[int, int]] = set()
    views: list[WorkspaceCandidateView] = []
    for candidate, (result, run_directory, run) in zip(
        candidates, loaded_runs, strict=True
    ):
        output_path = _artifact_path(run_directory, run, "output")
        output = _copy_asset(
            output_path,
            case_directory / f"{candidate.candidate_id}.png",
            destination,
        )
        output_dimensions.add((output.width, output.height))
        roi_metrics = run.quality_metrics.get("roi_metrics", {})
        metrics = dict(run.quality_metrics)
        if include_performance_metrics:
            metrics["total_seconds"] = result.total_seconds
        views.append(
            WorkspaceCandidateView(
                candidate_id=candidate.candidate_id,
                output=output,
                metrics=_scalar_metrics(metrics),
                roi_metrics={
                    str(roi_id): _scalar_metrics(values)
                    for roi_id, values in roi_metrics.items()
                    if isinstance(roi_metrics, dict) and isinstance(values, dict)
                }
                if isinstance(roi_metrics, dict)
                else {},
                postprocess=load_postprocess_diagnostics(run_directory, run),
            )
        )
    if len(output_dimensions) != 1:
        raise WorkspaceError(f"Case {case_id!r} candidate output dimensions differ")
    rois = _shared_rois(case_id, [run for _, _, run in loaded_runs])
    width, height = next(iter(output_dimensions))
    for roi in rois:
        if roi.x + roi.width > width or roi.y + roi.height > height:
            raise WorkspaceError(f"Case {case_id!r} ROI {roi.roi_id!r} exceeds output bounds")
    return WorkspaceCase(
        case_id=case_id,
        family=next(iter(families)),
        original=original,
        reference=reference,
        candidates=views,
        rois=rois,
    )


def _load_case_run(
    session: _LoadedSession,
    result: CaseBenchmarkRecord,
) -> tuple[CaseBenchmarkRecord, Path, RunRecord]:
    assert result.run_directory is not None
    run_manifest = _safe_regular_file(session.directory, f"{result.run_directory}/run.json")
    try:
        run = RunRecord.model_validate_json(run_manifest.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise WorkspaceError(f"Invalid run manifest {run_manifest}: {exc}") from exc
    if run.status is not RunStatus.SUCCEEDED:
        raise WorkspaceError(
            f"Session marks case {result.case_id!r} successful but run is {run.status.value}"
        )
    if result.run_id and result.run_id != run.run_id:
        raise WorkspaceError(f"Case {result.case_id!r} run id differs from session index")
    return result, run_manifest.parent, run


def _artifact_path(run_directory: Path, run: RunRecord, key: str) -> Path:
    relative = run.artifacts.get(key)
    if not relative:
        raise WorkspaceError(f"Run {run.run_id} has no {key!r} artifact")
    path = _safe_regular_file(run_directory, relative)
    recorded = _recorded_artifact_sha256(run, key)
    if recorded is not None and sha256_file(path) != recorded:
        raise WorkspaceError(f"Run {run.run_id} {key!r} SHA-256 differs from run.json")
    return path


def _recorded_artifact_sha256(run: RunRecord, key: str) -> str | None:
    section: object
    if key == "input_normalized":
        section = run.input.get("normalized") if run.input else None
    elif key == "reference_normalized":
        section = run.reference.get("normalized") if run.reference else None
    elif key == "output":
        section = run.output
    else:
        return None
    if not isinstance(section, dict):
        return None
    value = section.get("sha256")
    return value if isinstance(value, str) else None


def _safe_regular_file(root: Path, relative: str) -> Path:
    if not relative or Path(relative).is_absolute():
        raise WorkspaceError(f"Artifact path must be relative: {relative!r}")
    base = root.resolve()
    candidate = base.joinpath(relative)
    current = base
    for part in Path(relative).parts:
        if part in {"", "."}:
            continue
        current = current / part
        if current.is_symlink():
            raise WorkspaceError(f"Symlink is not allowed in evidence paths: {current}")
    try:
        resolved = candidate.resolve(strict=True)
        resolved.relative_to(base)
    except (FileNotFoundError, ValueError) as exc:
        raise WorkspaceError(f"Evidence path escapes or is missing: {relative!r}") from exc
    if not stat.S_ISREG(resolved.stat().st_mode):
        raise WorkspaceError(f"Evidence path is not a regular file: {resolved}")
    return resolved


def _require_same_hash(case_id: str, label: str, paths: list[Path]) -> None:
    hashes = {sha256_file(path) for path in paths}
    if len(hashes) != 1:
        raise WorkspaceError(f"Case {case_id!r} {label} differs between sessions")


def _copy_asset(source: Path, destination: Path, root: Path) -> WorkspaceAsset:
    shutil.copyfile(source, destination)
    with Image.open(destination) as image:
        width, height = image.size
        image.verify()
    return WorkspaceAsset(
        path=destination.relative_to(root).as_posix(),
        sha256=sha256_file(destination),
        width=width,
        height=height,
    )


def _shared_rois(case_id: str, runs: list[RunRecord]) -> list[WorkspaceRoi]:
    normalized = [_normalize_rois(run.context.get("rois", [])) for run in runs]
    if any(items != normalized[0] for items in normalized[1:]):
        raise WorkspaceError(f"Case {case_id!r} ROI definitions differ between sessions")
    return [WorkspaceRoi(**item) for item in normalized[0]]


def _normalize_rois(value: object) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    normalized: list[dict[str, Any]] = []
    for item in value:
        if not isinstance(item, dict) or "id" not in item:
            continue
        normalized.append(
            {
                "roi_id": str(item["id"]),
                "label": str(item.get("label") or item["id"]),
                "x": int(item["x"]),
                "y": int(item["y"]),
                "width": int(item["width"]),
                "height": int(item["height"]),
            }
        )
    return normalized


def _scalar_metrics(values: dict[str, object]) -> dict[str, ScalarMetric]:
    scalar: dict[str, ScalarMetric] = {}
    for key, value in values.items():
        if (
            value is None
            or isinstance(value, (str, bool, int))
            or (
                isinstance(value, float)
                and value == value
                and abs(value) != float("inf")
            )
        ):
            scalar[key] = value
    return scalar


def _safe_id(value: str) -> str:
    normalized = "".join(character if character.isalnum() else "-" for character in value)
    normalized = "-".join(part for part in normalized.split("-") if part).lower()
    if not normalized:
        normalized = hashlib.sha256(value.encode()).hexdigest()[:12]
    return f"{normalized[:64]}-{hashlib.sha256(value.encode()).hexdigest()[:8]}"


def _write_viewer(destination: Path, workspace: ComparisonWorkspaceRecord) -> None:
    template_text = (
        resources.files("raster_upscale.comparison") / "workspace.html.j2"
    ).read_text(encoding="utf-8")
    environment = Environment(
        autoescape=select_autoescape(
            enabled_extensions=("html", "xml", "j2"),
            default_for_string=True,
        ),
        auto_reload=False,
    )
    embedded = json.dumps(
        workspace.model_dump(mode="json"),
        ensure_ascii=False,
        separators=(",", ":"),
    ).replace("</", "<\\/")
    rendered = environment.from_string(template_text).render(
        workspace=workspace.model_dump(mode="json"),
        workspace_json=embedded,
    )
    write_text_atomic(destination / "index.html", rendered)


def _publish_directory(staging: Path, destination: Path, *, overwrite: bool) -> None:
    rollback = destination.with_name(f".{destination.name}.rollback")
    if rollback.exists() or rollback.is_symlink():
        raise WorkspaceError(f"Workspace rollback path already exists: {rollback}")
    if not destination.exists() and not destination.is_symlink():
        staging.replace(destination)
        _fsync_directory(destination.parent)
        return
    if not overwrite:
        raise WorkspaceError(f"Workspace destination already exists: {destination}")
    if destination.is_symlink() or not destination.is_dir():
        raise WorkspaceError(f"Workspace destination must be a regular directory: {destination}")
    destination.replace(rollback)
    try:
        staging.replace(destination)
        _fsync_directory(destination.parent)
    except BaseException:
        rollback.replace(destination)
        raise
    with suppress(OSError):
        shutil.rmtree(rollback)
    _fsync_directory(destination.parent)


def _fsync_directory(directory: Path) -> None:
    if os.name == "nt":
        return
    descriptor = os.open(directory, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
