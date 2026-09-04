from __future__ import annotations

import os
import shutil
import time
import uuid
from pathlib import Path
from typing import Literal

from pydantic import ValidationError

from raster_upscale.audition.crop import extract_audition_output, prepare_audition_crop
from raster_upscale.audition.schema import (
    AuditionCandidateResult,
    AuditionCropArtifact,
    AuditionExecutionCandidate,
    AuditionResult,
    AuditionRoiPlan,
    AuditionRuntimeIdentity,
    PixelRect,
    audition_cache_key,
    audition_candidate_from_recipe,
    build_audition_roi_plan,
)
from raster_upscale.image.io import inspect_image, sha256_file
from raster_upscale.jobs.cancellation import CancellationToken, JobInterrupted
from raster_upscale.jobs.schema import fingerprint_sha256
from raster_upscale.progress import ProgressCallback, ProgressTracker
from raster_upscale.recipes.artifacts import attach_recipe_artifacts
from raster_upscale.recipes.repository import resolve_recipe
from raster_upscale.recipes.schema import UpscaleRecipe
from raster_upscale.runs.orchestrator import RunOrchestrator
from raster_upscale.runs.session import ModelSession
from raster_upscale.storage import write_json_atomic


class AuditionRunner:
    def __init__(
        self,
        orchestrator: RunOrchestrator | None = None,
        *,
        max_cache_entries: int = 12,
        max_cache_bytes: int = 1024 * 1024 * 1024,
    ) -> None:
        if max_cache_entries < 1 or max_cache_bytes < 1:
            raise ValueError("audition cache limits must be positive")
        self.orchestrator = orchestrator or RunOrchestrator()
        self.max_cache_entries = max_cache_entries
        self.max_cache_bytes = max_cache_bytes

    def run(
        self,
        *,
        source: Path,
        cache_root: Path,
        scale: Literal[2, 4],
        roi: PixelRect,
        candidates: list[AuditionExecutionCandidate],
        context_pixels: int | None = None,
        operation_id: str | None = None,
        progress: ProgressCallback | None = None,
        cancellation: CancellationToken | None = None,
    ) -> AuditionResult:
        started = time.perf_counter()
        _check_cancellation(cancellation)
        source = _regular_source(source)
        metadata = inspect_image(source)
        resolved_candidates = [
            (
                specification,
                resolve_recipe(
                    model_id=specification.model_id,
                    intent=specification.intent,
                    domain=specification.domain,
                    parameters=specification.parameters,
                ),
            )
            for specification in candidates
        ]
        plan = build_audition_roi_plan(
            source_sha256=metadata.sha256,
            source_width=metadata.display_width,
            source_height=metadata.display_height,
            scale=scale,
            roi=roi,
            candidates=[
                audition_candidate_from_recipe(
                    candidate_id=specification.candidate_id,
                    label=specification.label,
                    recipe=recipe,
                    seed=specification.seed,
                )
                for specification, recipe in resolved_candidates
            ],
            context_pixels=context_pixels,
        )
        root = _private_cache_root(cache_root)
        audition_root = _private_child_directory(root, "auditions-v1")
        workspace = _private_child_directory(audition_root, plan.plan_sha256)
        _persist_exact_plan(workspace / "plan.json", plan)
        crop, crop_cache_hit = _load_or_prepare_crop(source, workspace, plan)

        tracker = ProgressTracker(progress, operation_id=operation_id)
        tracker.begin(
            "audition-candidates",
            total=len(resolved_candidates),
            unit="candidates",
            message=f"Calcul local de {len(resolved_candidates)} traitements sur la zone",
        )
        outcomes: list[AuditionCandidateResult] = []
        for index, (specification, recipe) in enumerate(resolved_candidates, start=1):
            _check_cancellation(cancellation)
            candidate_started = time.perf_counter()
            try:
                outcome = self._run_candidate(
                    workspace=workspace,
                    crop=crop,
                    plan=plan,
                    specification=specification,
                    recipe=recipe,
                    progress=progress,
                    cancellation=cancellation,
                )
            except JobInterrupted:
                raise
            except (OSError, RuntimeError, ValueError) as error:
                candidate = next(
                    item
                    for item in plan.candidates
                    if item.candidate_id == specification.candidate_id
                )
                outcome = AuditionCandidateResult(
                    candidate_id=candidate.candidate_id,
                    label=candidate.label,
                    model_id=candidate.model_id,
                    recipe_sha256=candidate.recipe_sha256,
                    treatment_sha256=candidate.treatment_sha256,
                    plan_sha256=plan.plan_sha256,
                    status="failed",
                    duration_ms=round((time.perf_counter() - candidate_started) * 1_000),
                    error=_bounded_error(error),
                )
            outcomes.append(outcome)
            tracker.update(
                index,
                message=f"{outcome.label} : {'prêt' if outcome.status == 'succeeded' else 'échec'}",
            )

        succeeded = sum(item.status == "succeeded" for item in outcomes)
        status: Literal["succeeded", "partial", "failed"] = (
            "succeeded" if succeeded == len(outcomes) else "partial" if succeeded else "failed"
        )
        warnings = [
            "Une audition locale porte uniquement sur la zone choisie et ne prédit pas le rendu complet."
        ]
        try:
            _prune_audition_cache(
                audition_root,
                keep=workspace,
                max_entries=self.max_cache_entries,
                max_bytes=self.max_cache_bytes,
            )
        except OSError as error:
            warnings.append(f"Nettoyage du cache différé : {_bounded_error(error)}")
        result = AuditionResult(
            audition_id=f"audition-{plan.plan_sha256[:16]}",
            audition_directory=str(workspace),
            status=status,
            plan=plan,
            crop=crop,
            crop_cache_hit=crop_cache_hit,
            candidates=outcomes,
            duration_ms=round((time.perf_counter() - started) * 1_000),
            warnings=warnings,
        )
        write_json_atomic(workspace / "audition.json", result.model_dump(mode="json"))
        os.utime(workspace, None)
        return result

    def _run_candidate(
        self,
        *,
        workspace: Path,
        crop: AuditionCropArtifact,
        plan: AuditionRoiPlan,
        specification: AuditionExecutionCandidate,
        recipe: UpscaleRecipe,
        progress: ProgressCallback | None,
        cancellation: CancellationToken | None,
    ) -> AuditionCandidateResult:
        started = time.perf_counter()
        sessions_root = _private_child_directory(workspace, "sessions")
        session_directory = sessions_root / (f"{specification.candidate_id}-{uuid.uuid4().hex}")
        session: ModelSession | None = None
        try:
            session = self.orchestrator.open_session(
                model_id=specification.model_id,
                session_directory=session_directory,
                device=specification.device,
                dtype=specification.dtype,
                seed=specification.seed,
                parameters=recipe.parameters,
                model_path=specification.model_path,
                cancellation=cancellation,
            )
            runtime = _runtime_identity(session)
            key = audition_cache_key(plan, specification.candidate_id, runtime)
            candidates_root = _private_child_directory(workspace, "candidates")
            candidate_root = _private_child_directory(candidates_root, key)
            receipt_path = candidate_root / "candidate.json"
            output_path = candidate_root / "output.png"
            cached = _load_cached_candidate(
                receipt_path=receipt_path,
                output_path=output_path,
                plan=plan,
                specification=specification,
                recipe=recipe,
                runtime=runtime,
                cache_key=key,
            )
            if cached is not None:
                return cached.model_copy(
                    update={
                        "cache_hit": True,
                        "duration_ms": round((time.perf_counter() - started) * 1_000),
                    }
                )
            receipt_path.unlink(missing_ok=True)
            output_path.unlink(missing_ok=True)
            _check_cancellation(cancellation)
            record, run_directory = self.orchestrator.run(
                model_id=specification.model_id,
                source_path=Path(crop.path),
                output_root=candidate_root / "runs",
                scale=plan.scale,
                target_width=None,
                target_height=None,
                device=specification.device,
                dtype=specification.dtype,
                seed=specification.seed,
                parameters=recipe.parameters,
                model_path=session.model_path,
                context={
                    "audition_id": f"audition-{plan.plan_sha256[:16]}",
                    "audition_plan_sha256": plan.plan_sha256,
                    "audition_candidate_id": specification.candidate_id,
                    "audition_treatment_sha256": next(
                        item.treatment_sha256
                        for item in plan.candidates
                        if item.candidate_id == specification.candidate_id
                    ),
                    "audition_source_roi": plan.roi.model_dump(mode="json"),
                    "audition_context_crop": plan.crop.model_dump(mode="json"),
                    "audition_output_roi": plan.output_roi.model_dump(mode="json"),
                    "audition_crop_sha256": crop.crop_sha256,
                },
                generate_report=False,
                model_session=session,
                progress=progress,
                cancellation=cancellation,
                prepare_hook=lambda prepared_record, prepared_directory: attach_recipe_artifacts(
                    record=prepared_record,
                    run_directory=prepared_directory,
                    recipe=recipe,
                ),
            )
            canonical_output = run_directory / record.artifacts["output"]
            output_sha256, output_width, output_height = extract_audition_output(
                canonical_output,
                output_path,
                plan,
            )
            candidate = next(
                item for item in plan.candidates if item.candidate_id == specification.candidate_id
            )
            result = AuditionCandidateResult(
                candidate_id=candidate.candidate_id,
                label=candidate.label,
                model_id=candidate.model_id,
                recipe_sha256=candidate.recipe_sha256,
                treatment_sha256=candidate.treatment_sha256,
                plan_sha256=plan.plan_sha256,
                status="succeeded",
                cache_hit=False,
                cache_key=key,
                output_path=str(output_path.resolve(strict=True)),
                output_sha256=output_sha256,
                output_width=output_width,
                output_height=output_height,
                run_directory=str(run_directory.resolve(strict=True)),
                runtime=runtime,
                reproducibility_status=session.reproducibility_status,
                duration_ms=round((time.perf_counter() - started) * 1_000),
            )
            write_json_atomic(receipt_path, result.model_dump(mode="json"))
            return result
        finally:
            try:
                if session is not None:
                    session.close()
            finally:
                if session_directory.exists():
                    shutil.rmtree(session_directory, ignore_errors=True)


def _regular_source(source: Path) -> Path:
    source = source.expanduser()
    if source.is_symlink() or not source.is_file():
        raise ValueError("audition source must be a regular non-symbolic image")
    return source.resolve(strict=True)


def _private_cache_root(root: Path) -> Path:
    root = root.expanduser()
    if root.is_symlink():
        raise ValueError("audition cache root cannot be a symbolic link")
    root.mkdir(parents=True, exist_ok=True)
    if not root.is_dir():
        raise ValueError("audition cache root must be a directory")
    return root.resolve(strict=True)


def _private_child_directory(parent: Path, name: str) -> Path:
    child = parent / name
    if child.is_symlink():
        raise ValueError("audition cache cannot contain symbolic links")
    child.mkdir(exist_ok=True)
    if not child.is_dir():
        raise ValueError("audition cache entry must be a directory")
    child = child.resolve(strict=True)
    if child.parent != parent.resolve(strict=True):
        raise ValueError("audition cache entry escapes its private root")
    if hasattr(child.stat(), "st_mode"):
        child.chmod(0o700)
    return child


def _persist_exact_plan(path: Path, plan: AuditionRoiPlan) -> None:
    if path.is_symlink():
        raise ValueError("stored audition plan cannot be a symbolic link")
    if path.exists():
        try:
            stored = AuditionRoiPlan.model_validate_json(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValidationError) as error:
            raise ValueError("stored audition plan is invalid") from error
        if stored != plan:
            raise ValueError("stored audition plan contradicts its content-addressed directory")
        return
    write_json_atomic(path, plan.model_dump(mode="json"))


def _load_or_prepare_crop(
    source: Path,
    workspace: Path,
    plan: AuditionRoiPlan,
) -> tuple[AuditionCropArtifact, bool]:
    crop_path = workspace / "crop.png"
    source_roi_path = workspace / "source-roi.png"
    receipt_path = workspace / "crop.json"
    if crop_path.is_symlink() or source_roi_path.is_symlink() or receipt_path.is_symlink():
        raise ValueError("audition crop cache cannot contain symbolic links")
    if crop_path.is_file() and receipt_path.is_file():
        try:
            artifact = AuditionCropArtifact.model_validate_json(
                receipt_path.read_text(encoding="utf-8")
            )
            metadata = inspect_image(crop_path)
            if (
                Path(artifact.path).resolve(strict=True) == crop_path.resolve(strict=True)
                and Path(artifact.source_roi_path).resolve(strict=True)
                == source_roi_path.resolve(strict=True)
                and artifact.source_sha256 == plan.source_sha256
                and artifact.plan_sha256 == plan.plan_sha256
                and artifact.crop_sha256 == sha256_file(crop_path)
                and artifact.source_roi_sha256 == sha256_file(source_roi_path)
                and (artifact.width, artifact.height) == (plan.crop.width, plan.crop.height)
                and (metadata.width, metadata.height) == (artifact.width, artifact.height)
                and (inspect_image(source_roi_path).width, inspect_image(source_roi_path).height)
                == (plan.roi.width, plan.roi.height)
            ):
                return artifact, True
        except (OSError, UnicodeError, ValidationError, ValueError):
            pass
    crop_path.unlink(missing_ok=True)
    source_roi_path.unlink(missing_ok=True)
    receipt_path.unlink(missing_ok=True)
    artifact = prepare_audition_crop(source, crop_path, plan)
    write_json_atomic(receipt_path, artifact.model_dump(mode="json"))
    return artifact, False


def _runtime_identity(session: ModelSession) -> AuditionRuntimeIdentity:
    resolved = session.runtime.resolved
    if resolved is None:
        raise RuntimeError("audition requires a resolved runtime before caching")
    material = {
        "model_id": session.manifest.id,
        "runtime": session.runtime.model_dump(mode="json"),
        "runtime_cache": session.runtime_cache.model_dump(mode="json"),
        "actual_dtype": session.actual_dtype,
    }
    return AuditionRuntimeIdentity(
        runtime_id=resolved.runtime_id,
        provider=resolved.provider,
        device=resolved.device,
        dtype=resolved.dtype,
        fingerprint_sha256=fingerprint_sha256(material),
    )


def _load_cached_candidate(
    *,
    receipt_path: Path,
    output_path: Path,
    plan: AuditionRoiPlan,
    specification: AuditionExecutionCandidate,
    recipe: UpscaleRecipe,
    runtime: AuditionRuntimeIdentity,
    cache_key: str,
) -> AuditionCandidateResult | None:
    if receipt_path.is_symlink() or output_path.is_symlink():
        return None
    if not receipt_path.is_file() or not output_path.is_file():
        return None
    try:
        result = AuditionCandidateResult.model_validate_json(
            receipt_path.read_text(encoding="utf-8")
        )
        output = Path(result.output_path or "").resolve(strict=True)
        run_directory = Path(result.run_directory or "").resolve(strict=True)
        candidate = next(
            item for item in plan.candidates if item.candidate_id == specification.candidate_id
        )
        if not (
            result.status == "succeeded"
            and result.candidate_id == specification.candidate_id
            and result.model_id == specification.model_id
            and result.recipe_sha256 == recipe.recipe_hash
            and result.treatment_sha256 == candidate.treatment_sha256
            and result.plan_sha256 == plan.plan_sha256
            and result.cache_key == cache_key
            and result.runtime == runtime
            and output == output_path.resolve(strict=True)
            and output.parent == receipt_path.parent.resolve(strict=True)
            and run_directory.is_dir()
            and run_directory.is_relative_to(receipt_path.parent.resolve(strict=True))
            and result.output_sha256 == sha256_file(output)
            and (result.output_width, result.output_height)
            == (plan.output_roi.width, plan.output_roi.height)
        ):
            return None
        metadata = inspect_image(output)
        if (metadata.width, metadata.height) != (
            result.output_width,
            result.output_height,
        ):
            return None
        return result
    except (OSError, StopIteration, UnicodeError, ValidationError, ValueError):
        return None


def _check_cancellation(cancellation: CancellationToken | None) -> None:
    if cancellation is not None:
        cancellation.raise_if_requested()


def _bounded_error(error: Exception) -> str:
    text = f"{type(error).__name__}: {error}".strip()
    return text[:2_048] or "RuntimeError: audition candidate failed"


def _prune_audition_cache(
    root: Path,
    *,
    keep: Path,
    max_entries: int,
    max_bytes: int,
) -> None:
    keep = keep.resolve(strict=True)
    entries: list[tuple[Path, int, float]] = []
    for entry in root.iterdir():
        if entry == keep or entry.is_symlink() or not entry.is_dir():
            continue
        try:
            if len(entry.name) != 64 or any(
                character not in "0123456789abcdef" for character in entry.name
            ):
                continue
            if entry.resolve(strict=True).parent != root.resolve(strict=True):
                continue
            plan = AuditionRoiPlan.model_validate_json(
                (entry / "plan.json").read_text(encoding="utf-8")
            )
            if plan.plan_sha256 != entry.name:
                continue
            size = _safe_tree_size(entry)
            if size is None:
                continue
            entries.append((entry, size, entry.stat().st_mtime))
        except (OSError, UnicodeError, ValidationError):
            continue

    keep_size = _safe_tree_size(keep) or 0
    total_size = keep_size + sum(size for _, size, _ in entries)
    total_entries = len(entries) + 1
    for entry, size, _ in sorted(entries, key=lambda item: item[2]):
        if total_entries <= max_entries and total_size <= max_bytes:
            break
        shutil.rmtree(entry)
        total_entries -= 1
        total_size -= size


def _safe_tree_size(root: Path) -> int | None:
    total = 0
    for directory, directory_names, file_names in os.walk(root, followlinks=False):
        current = Path(directory)
        for name in [*directory_names, *file_names]:
            path = current / name
            if path.is_symlink():
                return None
            if path.is_file():
                total += path.stat().st_size
    return total
