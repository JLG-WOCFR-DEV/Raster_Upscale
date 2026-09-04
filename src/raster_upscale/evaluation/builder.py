from __future__ import annotations

import hashlib
import itertools
import json
import random
import re
import shutil
import uuid
import zipfile
from datetime import UTC, datetime
from importlib import resources
from pathlib import Path, PurePosixPath
from typing import Literal, cast

from jinja2 import Environment, select_autoescape
from markupsafe import Markup
from PIL import Image

from raster_upscale.benchmark.schema import (
    BenchmarkSessionRecord,
    CaseBenchmarkRecord,
    CaseBenchmarkStatus,
)
from raster_upscale.evaluation.coverage import EvaluationCoverage, build_coverage, validate_coverage
from raster_upscale.evaluation.questions import build_questions
from raster_upscale.evaluation.schema import (
    EvaluationAnswerKey,
    EvaluationAsset,
    EvaluationCandidateView,
    EvaluationItem,
    EvaluationRecord,
    EvaluationSourceSession,
)
from raster_upscale.image.io import sha256_file
from raster_upscale.runs.schema import RunRecord, RunStatus
from raster_upscale.storage import write_json_atomic


class EvaluationError(ValueError):
    """Raised when benchmark sessions cannot form a valid blind evaluation."""


class _LoadedSession:
    def __init__(self, directory: Path, record: BenchmarkSessionRecord) -> None:
        self.directory = directory
        self.record = record
        self.results = {
            result.case_id: result
            for result in record.results
            if result.status is CaseBenchmarkStatus.SUCCEEDED and result.run_directory
        }


class EvaluationBuilder:
    def create(
        self,
        *,
        session_directories: list[Path],
        output_directory: Path,
        random_seed: int = 20260803,
        locale: str = "fr",
        question_ids: list[str] | None = None,
        families: list[str] | None = None,
        case_ids: list[str] | None = None,
        include_full: bool = True,
        include_rois: bool = True,
        max_pairs_per_case: int | None = None,
        overwrite: bool = False,
    ) -> tuple[EvaluationRecord, Path]:
        if len(session_directories) < 2:
            raise EvaluationError("At least two benchmark sessions are required")
        if not include_full and not include_rois:
            raise EvaluationError("At least one evaluation view must be enabled")
        if max_pairs_per_case is not None and max_pairs_per_case < 1:
            raise EvaluationError("max_pairs_per_case must be at least 1")

        sessions = [_load_session(path) for path in session_directories]
        _validate_source_sessions(sessions)
        selected_cases = _select_common_cases(sessions, families=families, case_ids=case_ids)
        questions = build_questions(locale, question_ids)

        destination = output_directory.resolve()
        if destination.exists():
            if not overwrite:
                raise EvaluationError(f"Evaluation directory already exists: {destination}")
            shutil.rmtree(destination)
        assets_directory = destination / "assets"
        assets_directory.mkdir(parents=True)

        rng = random.Random(random_seed)
        candidate_ids = _make_candidate_ids(rng, len(sessions))
        model_counts: dict[str, int] = {}
        for session in sessions:
            model_counts[session.record.model_id] = model_counts.get(session.record.model_id, 0) + 1
        source_sessions = [
            EvaluationSourceSession(
                candidate_id=candidate_id,
                session_id=session.record.session_id,
                model_id=session.record.model_id,
                comparison_label=(
                    session.record.model_id
                    if model_counts[session.record.model_id] == 1
                    else f"{session.record.model_id}@{session.record.session_id[-8:]}"
                ),
                session_sha256=sha256_file(session.directory / "session.json"),
                parameters=session.record.parameters,
                device=session.record.device,
                dtype=session.record.dtype,
            )
            for candidate_id, session in zip(candidate_ids, sessions, strict=True)
        ]

        items: list[EvaluationItem] = []
        for case_id in selected_cases:
            run_records = [_load_case_run(session, case_id) for session in sessions]
            _validate_case_alignment(case_id, run_records)
            views = _common_views(
                run_records,
                include_full=include_full,
                include_rois=include_rois,
                locale=locale,
            )
            pair_indices = list(itertools.combinations(range(len(sessions)), 2))
            case_rng = random.Random(f"{random_seed}:{case_id}")
            case_rng.shuffle(pair_indices)
            if max_pairs_per_case is not None:
                pair_indices = pair_indices[:max_pairs_per_case]

            for view_id, view_label, artifact_keys in views:
                for pair_number, (first_index, second_index) in enumerate(pair_indices, start=1):
                    item_id = _safe_id(f"{case_id}-{view_id}-p{pair_number}")
                    item_directory = assets_directory / item_id
                    item_directory.mkdir(parents=True, exist_ok=False)

                    left_index, right_index = first_index, second_index
                    if case_rng.random() < 0.5:
                        left_index, right_index = right_index, left_index

                    source_asset = _copy_artifact(
                        run_records[0][0],
                        run_records[0][1],
                        artifact_keys["source"],
                        item_directory / "source.png",
                    )
                    reference_asset = None
                    reference_key = artifact_keys.get("reference")
                    if reference_key and reference_key in run_records[0][1].artifacts:
                        reference_asset = _copy_artifact(
                            run_records[0][0],
                            run_records[0][1],
                            reference_key,
                            item_directory / "reference.png",
                        )
                    left_asset = _copy_artifact(
                        run_records[left_index][0],
                        run_records[left_index][1],
                        artifact_keys["output"],
                        item_directory / "left.png",
                    )
                    right_asset = _copy_artifact(
                        run_records[right_index][0],
                        run_records[right_index][1],
                        artifact_keys["output"],
                        item_directory / "right.png",
                    )
                    items.append(
                        EvaluationItem(
                            item_id=item_id,
                            case_id=case_id,
                            family=str(run_records[0][1].context.get("family") or "unknown"),
                            view_id=view_id,
                            view_label=view_label,
                            source=source_asset,
                            reference=reference_asset,
                            left=EvaluationCandidateView(
                                candidate_id=candidate_ids[left_index],
                                asset=left_asset,
                            ),
                            right=EvaluationCandidateView(
                                candidate_id=candidate_ids[right_index],
                                asset=right_asset,
                            ),
                        )
                    )

        if not items:
            raise EvaluationError("No comparable full-image or ROI views were found")
        rng.shuffle(items)
        evaluation_id = _make_evaluation_id()
        evaluation = EvaluationRecord(
            evaluation_id=evaluation_id,
            created_at=datetime.now(UTC),
            locale=cast(Literal["en", "fr"], locale),
            random_seed=random_seed,
            source_corpus_sha256=sessions[0].record.corpus_sha256,
            questions=questions,
            items=items,
            artifacts={
                "viewer": "index.html",
                "answer_key": "answer-key.json",
                "evaluator_package": "evaluator-package.zip",
                "coverage": "coverage.json",
            },
        )
        answer_key = EvaluationAnswerKey(
            evaluation_id=evaluation_id,
            source_sessions=source_sessions,
        )
        _write_json(destination / "evaluation.json", evaluation.model_dump(mode="json"))
        _write_json(destination / "answer-key.json", answer_key.model_dump(mode="json"))
        coverage = build_coverage(
            evaluation,
            answer_key,
            [session.record for session in sessions],
            requested_cases=case_ids,
            requested_families=families,
        )
        _write_json(destination / "coverage.json", coverage.model_dump(mode="json"))
        _write_viewer(destination, evaluation)
        (destination / "README.txt").write_text(
            _readme_text(locale, evaluation),
            encoding="utf-8",
        )
        _write_evaluator_package(destination)
        validation_errors = validate_evaluation_directory(destination)
        if validation_errors:
            raise EvaluationError("Generated evaluation is invalid:\n" + "\n".join(validation_errors))
        return evaluation, destination


def validate_evaluation_directory(directory: Path) -> list[str]:
    root = directory.resolve()
    errors: list[str] = []
    try:
        evaluation = EvaluationRecord.model_validate_json(
            (root / "evaluation.json").read_text(encoding="utf-8")
        )
    except (OSError, ValueError) as exc:
        return [f"evaluation.json: {exc}"]
    try:
        answer_key = EvaluationAnswerKey.model_validate_json(
            (root / "answer-key.json").read_text(encoding="utf-8")
        )
    except (OSError, ValueError) as exc:
        return [f"answer-key.json: {exc}"]
    if answer_key.evaluation_id != evaluation.evaluation_id:
        errors.append("answer-key evaluation_id does not match evaluation.json")
    if "coverage" in evaluation.artifacts:
        try:
            coverage = EvaluationCoverage.model_validate_json(
                _safe_child(root, evaluation.artifacts["coverage"]).read_bytes()
            )
            validate_coverage(coverage, evaluation, answer_key)
        except (OSError, ValueError) as exc:
            errors.append(f"coverage.json: {exc}")
    candidates = {source.candidate_id for source in answer_key.source_sessions}
    if len(candidates) != len(answer_key.source_sessions):
        errors.append("answer-key candidate ids are not unique")
    item_ids: set[str] = set()
    for item in evaluation.items:
        if item.item_id in item_ids:
            errors.append(f"duplicate item id: {item.item_id}")
        item_ids.add(item.item_id)
        for candidate in (item.left, item.right):
            if candidate.candidate_id not in candidates:
                errors.append(
                    f"item {item.item_id} references unknown candidate {candidate.candidate_id}"
                )
        if item.left.candidate_id == item.right.candidate_id:
            errors.append(f"item {item.item_id} compares a candidate with itself")
        asset_pairs: list[tuple[str, EvaluationAsset | None]] = [
            ("source", item.source),
            ("reference", item.reference),
            ("left", item.left.asset),
            ("right", item.right.asset),
        ]
        for label, asset in asset_pairs:
            if asset is None:
                continue
            path = _safe_child(root, asset.path)
            if not path.is_file():
                errors.append(f"item {item.item_id} missing {label} asset: {asset.path}")
                continue
            if path.stat().st_size == 0:
                errors.append(f"item {item.item_id} has empty {label} asset: {asset.path}")
            actual_hash = sha256_file(path)
            if actual_hash != asset.sha256:
                errors.append(f"item {item.item_id} {label} SHA-256 mismatch")
            try:
                with Image.open(path) as image:
                    if image.size != (asset.width, asset.height):
                        errors.append(
                            f"item {item.item_id} {label} dimensions differ from manifest"
                        )
            except OSError as exc:
                errors.append(f"item {item.item_id} invalid {label} image: {exc}")
    if not (root / "index.html").is_file():
        errors.append("missing index.html")
    package_path = root / evaluation.artifacts.get("evaluator_package", "evaluator-package.zip")
    if not package_path.is_file():
        errors.append("missing evaluator-package.zip")
    else:
        try:
            with zipfile.ZipFile(package_path, "r") as archive:
                names = archive.namelist()
                members = set(names)
                if len(names) != len(members):
                    errors.append("evaluator package contains duplicate member names")
                if any(PurePosixPath(name).is_absolute() or ".." in PurePosixPath(name).parts for name in names):
                    errors.append("evaluator package contains an unsafe member path")
                if "answer-key.json" in members:
                    errors.append("evaluator package must not contain answer-key.json")
                asset_records = [
                    asset
                    for item in evaluation.items
                    for asset in (item.source, item.reference, item.left.asset, item.right.asset)
                    if asset is not None
                ]
                required_members = {"evaluation.json", "index.html", "README.txt"} | {
                    asset.path for asset in asset_records
                }
                missing_members = required_members - members
                extra_members = members - required_members
                if missing_members:
                    errors.append(
                        "evaluator package missing: " + ", ".join(sorted(missing_members))
                    )
                if extra_members:
                    errors.append(
                        "evaluator package contains undeclared members: "
                        + ", ".join(sorted(extra_members))
                    )
                for asset in asset_records:
                    if asset.path not in members:
                        continue
                    digest = hashlib.sha256(archive.read(asset.path)).hexdigest()
                    if digest != asset.sha256:
                        errors.append(f"evaluator package SHA-256 mismatch: {asset.path}")
                if "evaluation.json" in members:
                    packaged = EvaluationRecord.model_validate_json(archive.read("evaluation.json"))
                    if packaged != evaluation:
                        errors.append(
                            "packaged evaluation.json differs from the organizer manifest"
                        )
                for name in ("index.html", "README.txt"):
                    if name in members:
                        if not (root / name).is_file():
                            errors.append(f"missing organizer copy: {name}")
                        elif archive.read(name) != (root / name).read_bytes():
                            errors.append(f"packaged {name} differs from the organizer copy")
        except (zipfile.BadZipFile, OSError, ValueError) as exc:
            errors.append(f"invalid evaluator-package.zip: {exc}")
    return errors


def _load_session(directory: Path) -> _LoadedSession:
    root = directory.resolve()
    path = root / "session.json"
    if not path.is_file():
        raise EvaluationError(f"Missing benchmark session record: {path}")
    try:
        record = BenchmarkSessionRecord.model_validate_json(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise EvaluationError(f"Invalid benchmark session {path}: {exc}") from exc
    if not record.completed_at:
        raise EvaluationError(f"Benchmark session is incomplete: {record.session_id}")
    return _LoadedSession(root, record)


def _validate_source_sessions(sessions: list[_LoadedSession]) -> None:
    session_ids = [session.record.session_id for session in sessions]
    if len(set(session_ids)) != len(session_ids):
        raise EvaluationError("The same benchmark session was supplied more than once")
    corpus_hashes = {session.record.corpus_sha256 for session in sessions}
    if len(corpus_hashes) != 1:
        raise EvaluationError("Benchmark sessions must use the same corpus manifest hash")


def _select_common_cases(
    sessions: list[_LoadedSession],
    *,
    families: list[str] | None,
    case_ids: list[str] | None,
) -> list[str]:
    common = set(sessions[0].results)
    for session in sessions[1:]:
        common &= set(session.results)
    requested = set(case_ids or [])
    if requested:
        missing = requested - common
        if missing:
            raise EvaluationError(
                "Requested case ids are not successful in every session: " + ", ".join(sorted(missing))
            )
        common &= requested
    ordered: list[str] = []
    for result in sessions[0].record.results:
        if result.case_id not in common:
            continue
        if families and result.family not in families:
            continue
        ordered.append(result.case_id)
    if not ordered:
        raise EvaluationError("No successful common cases match the selected filters")
    return ordered


def _load_case_run(session: _LoadedSession, case_id: str) -> tuple[Path, RunRecord]:
    result: CaseBenchmarkRecord = session.results[case_id]
    assert result.run_directory is not None
    run_directory = _safe_child(session.directory, result.run_directory)
    run_path = run_directory / "run.json"
    if not run_path.is_file():
        raise EvaluationError(f"Missing run.json for case {case_id} in {session.record.session_id}")
    record = RunRecord.model_validate_json(run_path.read_text(encoding="utf-8"))
    if record.status is not RunStatus.SUCCEEDED:
        raise EvaluationError(f"Run {record.run_id} is not successful")
    return run_directory, record


def _validate_case_alignment(case_id: str, runs: list[tuple[Path, RunRecord]]) -> None:
    input_hashes = {
        str(run.input.get("normalized", {}).get("sha256"))
        for _, run in runs
        if isinstance(run.input, dict)
    }
    if len(input_hashes) != 1:
        raise EvaluationError(f"Normalized source differs across sessions for case {case_id}")
    reference_hashes = {
        str(run.reference.get("normalized", {}).get("sha256"))
        for _, run in runs
        if isinstance(run.reference, dict)
    }
    if len(reference_hashes) > 1:
        raise EvaluationError(f"Reference differs across sessions for case {case_id}")
    geometries = {
        (
            run.geometry.target_width if run.geometry else None,
            run.geometry.target_height if run.geometry else None,
        )
        for _, run in runs
    }
    if len(geometries) != 1:
        raise EvaluationError(f"Target geometry differs across sessions for case {case_id}")


def _common_views(
    runs: list[tuple[Path, RunRecord]],
    *,
    include_full: bool,
    include_rois: bool,
    locale: str,
) -> list[tuple[str, str, dict[str, str]]]:
    views: list[tuple[str, str, dict[str, str]]] = []
    if include_full and all(
        {"input_preview", "output_preview"}.issubset(run.artifacts) for _, run in runs
    ):
        views.append(
            (
                "full",
                "Image complète" if locale == "fr" else "Full image",
                {
                    "source": "input_preview",
                    "output": "output_preview",
                    "reference": "reference_preview",
                },
            )
        )
    if include_rois:
        first_record = runs[0][1]
        for roi in first_record.context.get("rois", []):
            if not isinstance(roi, dict) or not roi.get("id"):
                continue
            roi_id = str(roi["id"])
            prefix = f"roi_{roi_id}"
            required = {f"{prefix}_input", f"{prefix}_output"}
            if not all(required.issubset(run.artifacts) for _, run in runs):
                continue
            views.append(
                (
                    f"roi-{_safe_id(roi_id)}",
                    str(roi.get("label") or roi_id),
                    {
                        "source": f"{prefix}_input",
                        "output": f"{prefix}_output",
                        "reference": f"{prefix}_reference",
                    },
                )
            )
    return views


def _copy_artifact(
    run_directory: Path,
    record: RunRecord,
    artifact_key: str,
    destination: Path,
) -> EvaluationAsset:
    if artifact_key not in record.artifacts:
        raise EvaluationError(f"Run {record.run_id} lacks artifact '{artifact_key}'")
    source = _safe_child(run_directory, record.artifacts[artifact_key])
    if not source.is_file():
        raise EvaluationError(f"Missing run artifact: {source}")
    shutil.copy2(source, destination)
    with Image.open(destination) as image:
        width, height = image.size
    evaluation_root = destination.parents[2]
    return EvaluationAsset(
        path=destination.relative_to(evaluation_root).as_posix(),
        sha256=sha256_file(destination),
        width=width,
        height=height,
    )


def _make_candidate_ids(rng: random.Random, count: int) -> list[str]:
    alphabet = "abcdefghjkmnpqrstuvwxyz23456789"
    values: set[str] = set()
    while len(values) < count:
        token = "".join(rng.choice(alphabet) for _ in range(8))
        values.add(f"candidate-{token}")
    return sorted(values)


def _write_viewer(destination: Path, evaluation: EvaluationRecord) -> None:
    template_text = (
        resources.files("raster_upscale.evaluation") / "evaluation.html.j2"
    ).read_text(encoding="utf-8")
    environment = Environment(
        autoescape=select_autoescape(
            enabled_extensions=("html", "xml", "j2"),
            default_for_string=True,
        ),
        auto_reload=False,
    )
    template = environment.from_string(template_text)
    # JSON is embedded in a <script> block; escape </ so it cannot break out of the tag.
    payload = json.dumps(evaluation.model_dump(mode="json"), ensure_ascii=False).replace(
        "</", "<\\/"
    )
    rendered = template.render(
        evaluation=evaluation.model_dump(mode="json"),
        evaluation_json=Markup(payload),
    )
    (destination / "index.html").write_text(rendered, encoding="utf-8")


def _write_evaluator_package(destination: Path) -> None:
    package_path = destination / "evaluator-package.zip"
    included_roots = (
        destination / "evaluation.json",
        destination / "index.html",
        destination / "README.txt",
    )
    with zipfile.ZipFile(
        package_path,
        mode="w",
        compression=zipfile.ZIP_DEFLATED,
        compresslevel=6,
    ) as archive:
        for path in included_roots:
            archive.write(path, arcname=path.name)
        for path in sorted((destination / "assets").rglob("*")):
            if path.is_file():
                archive.write(path, arcname=path.relative_to(destination).as_posix())


def _write_json(path: Path, payload: object) -> None:
    write_json_atomic(path, payload)


def _safe_child(root: Path, relative: str) -> Path:
    candidate = (root / relative).resolve()
    try:
        candidate.relative_to(root.resolve())
    except ValueError as exc:
        raise EvaluationError(f"Path escapes its declared root: {relative}") from exc
    return candidate


def _safe_id(value: str) -> str:
    safe = re.sub(r"[^a-zA-Z0-9-]+", "-", value).strip("-").lower()
    return safe[:96] or "item"


def _make_evaluation_id() -> str:
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    return f"{timestamp}_blind-ab_{uuid.uuid4().hex[:8]}"


def _readme_text(locale: str, evaluation: EvaluationRecord) -> str:
    if locale == "fr":
        return (
            "Évaluation A/B aveugle Raster_Upscale\n\n"
            "1. Ouvrir index.html dans un navigateur récent.\n"
            "2. Répondre sans ouvrir answer-key.json.\n"
            "3. Exporter les votes depuis l'interface.\n"
            "4. Conserver answer-key.json séparément des évaluateurs.\n\n"
            f"Évaluation : {evaluation.evaluation_id}\n"
            f"Comparaisons : {len(evaluation.items)}\n"
        )
    return (
        "Raster_Upscale blind A/B evaluation\n\n"
        "1. Open index.html in a recent browser.\n"
        "2. Answer without opening answer-key.json.\n"
        "3. Export votes from the interface.\n"
        "4. Keep answer-key.json away from evaluators.\n\n"
        f"Evaluation: {evaluation.evaluation_id}\n"
        f"Comparisons: {len(evaluation.items)}\n"
    )
