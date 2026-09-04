"""Assemble a benchmark session from external commercial upscaler outputs.

Used to put Topaz / Adobe / Upscayl / etc. into the same protocol as lab engines.
"""

from __future__ import annotations

import hashlib
import math
import re
import shutil
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from raster_upscale.benchmark.schema import (
    BenchmarkSessionRecord,
    CaseBenchmarkRecord,
    CaseBenchmarkStatus,
)
from raster_upscale.benchmark.summary import write_benchmark_exports
from raster_upscale.corpus.repository import load_corpus, save_corpus, validate_corpus_files
from raster_upscale.image.io import inspect_image, sha256_file
from raster_upscale.runs.importer import ExternalResultImporter
from raster_upscale.storage import write_json_atomic

_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"}


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CommercialChallengeCase(_StrictModel):
    case_id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    family: str
    input_file: str
    expected_output_names: list[str] = Field(min_length=1)
    expected_scale: float = Field(gt=0)
    reference_width: int = Field(gt=0)
    reference_height: int = Field(gt=0)

    @field_validator("input_file")
    @classmethod
    def require_input_basename(cls, value: str) -> str:
        if not value or Path(value).name != value:
            raise ValueError("commercial challenge input_file must be a basename")
        return value

    @field_validator("expected_output_names")
    @classmethod
    def require_output_basenames(cls, values: list[str]) -> list[str]:
        if len(values) != len(set(values)):
            raise ValueError("commercial challenge output names must be unique")
        if any(not value or Path(value).name != value for value in values):
            raise ValueError("commercial challenge output names must be basenames")
        return values


class CommercialChallengePrivacy(_StrictModel):
    local_only: Literal[True] = True
    user_content_included: Literal[False] = False
    absolute_paths_included: Literal[False] = False


class CommercialChallengeScope(_StrictModel):
    output_quality_only: Literal[True] = True
    performance_equity_claimed: Literal[False] = False
    timing_rule: Literal["host-specific"] = "host-specific"


class CommercialChallengeDocument(_StrictModel):
    schema_version: Literal[2] = 2
    kind: Literal["commercial-challenge"] = "commercial-challenge"
    challenge_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    corpus_id: str
    corpus_manifest: Literal["protocol/corpus.json"] = "protocol/corpus.json"
    corpus_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_corpus_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    cases: list[CommercialChallengeCase] = Field(min_length=1)
    instructions: str
    privacy: CommercialChallengePrivacy = Field(default_factory=CommercialChallengePrivacy)
    comparison_scope: CommercialChallengeScope = Field(default_factory=CommercialChallengeScope)

    @field_validator("cases")
    @classmethod
    def require_unique_cases(
        cls, values: list[CommercialChallengeCase]
    ) -> list[CommercialChallengeCase]:
        case_ids = [case.case_id for case in values]
        if len(case_ids) != len(set(case_ids)):
            raise ValueError("commercial challenge case ids must be unique")
        return values


class CommercialImportMetadata(_StrictModel):
    application: str = Field(min_length=1, max_length=120)
    application_version: str = Field(min_length=1, max_length=80)
    model_name: str = Field(min_length=1, max_length=160)
    preset: str = Field(min_length=1, max_length=160)
    execution_mode: Literal["local", "cloud"]
    output_color_space: str = Field(min_length=1, max_length=120)
    parameters: dict[str, Any] = Field(default_factory=dict)

    @field_validator(
        "application",
        "application_version",
        "model_name",
        "preset",
        "output_color_space",
    )
    @classmethod
    def normalize_text(cls, value: str) -> str:
        normalized = " ".join(value.split())
        if not normalized:
            raise ValueError("commercial import metadata cannot be blank")
        return normalized

    @model_validator(mode="after")
    def bound_parameters(self) -> CommercialImportMetadata:
        if len(self.parameters) > 32:
            raise ValueError("commercial import accepts at most 32 named parameters")
        for key, value in self.parameters.items():
            if not key or key.strip() != key or len(key) > 80:
                raise ValueError(f"invalid commercial parameter name: {key!r}")
            if isinstance(value, (dict, list)):
                raise ValueError(f"commercial parameter {key!r} must be scalar")
            if value is not None and not isinstance(value, (str, int, float, bool)):
                raise ValueError(f"commercial parameter {key!r} must be JSON scalar")
            if isinstance(value, float) and not math.isfinite(value):
                raise ValueError(f"commercial parameter {key!r} must be finite")
            if isinstance(value, str) and len(value) > 500:
                raise ValueError(f"commercial parameter {key!r} is too long")
        return self


class CommercialOutputReceipt(_StrictModel):
    case_id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    output_file: str
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    width: int = Field(gt=0)
    height: int = Field(gt=0)
    mode: str
    bit_depth: int | None
    icc_profile_sha256: str | None
    icc_profile_bytes: int = Field(ge=0)

    @field_validator("output_file")
    @classmethod
    def require_output_basename(cls, value: str) -> str:
        if not value or Path(value).name != value:
            raise ValueError("commercial output receipt path must be a basename")
        return value


class CommercialImportReceipt(_StrictModel):
    schema_version: Literal[1] = 1
    kind: Literal["commercial-challenge-import"] = "commercial-challenge-import"
    challenge_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    challenge_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    corpus_id: str
    corpus_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    metadata: CommercialImportMetadata
    outputs: list[CommercialOutputReceipt] = Field(min_length=1)

    @field_validator("outputs")
    @classmethod
    def require_unique_outputs(
        cls, values: list[CommercialOutputReceipt]
    ) -> list[CommercialOutputReceipt]:
        case_ids = [output.case_id for output in values]
        if len(case_ids) != len(set(case_ids)):
            raise ValueError("commercial import receipt case ids must be unique")
        return values


def _slug(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9-]+", "-", value).strip("-").lower()
    return slug[:48] or "external"


def find_result_for_case(results_dir: Path, case_id: str) -> Path | None:
    """Match ``case_id.png``, ``case_id_4x.png``, ``case_id-output.png``, etc."""
    matches = find_results_for_case(results_dir, case_id)
    return matches[0] if matches else None


def find_results_for_case(results_dir: Path, case_id: str) -> list[Path]:
    """Return every supported output matching a case in deterministic order."""
    results_dir = results_dir.resolve()
    matches: list[Path] = []
    for path in sorted(results_dir.iterdir()):
        if not path.is_file() or path.suffix.lower() not in _IMAGE_SUFFIXES:
            continue
        stem = path.stem.lower()
        if (
            stem == case_id.lower()
            or stem.startswith(case_id.lower() + "_")
            or stem.startswith(case_id.lower() + "-")
        ):
            matches.append(path)
    return matches


def _checked_challenge_document(
    challenge_directory: Path,
) -> tuple[Path, Path, CommercialChallengeDocument]:
    root = challenge_directory.resolve()
    if not root.is_dir():
        raise NotADirectoryError(root)
    manifest = root / "challenge.json"
    manifest_stat = manifest.lstat()
    if manifest.is_symlink() or not manifest.is_file():
        raise ValueError("challenge.json must be a regular local file")
    if manifest_stat.st_size > 256 * 1024:
        raise ValueError("challenge.json exceeds the 256 KiB contract limit")
    document = CommercialChallengeDocument.model_validate_json(manifest.read_text(encoding="utf-8"))
    portable_manifest = (root / document.corpus_manifest).resolve()
    try:
        portable_manifest.relative_to(root)
    except ValueError as exc:
        raise ValueError("commercial challenge corpus escapes its directory") from exc
    if portable_manifest.is_symlink() or not portable_manifest.is_file():
        raise ValueError("commercial challenge corpus must be a regular local file")
    if sha256_file(portable_manifest) != document.corpus_sha256:
        raise ValueError("commercial challenge corpus SHA-256 mismatch")
    corpus = load_corpus(portable_manifest)
    if corpus.id != document.corpus_id:
        raise ValueError("commercial challenge corpus identity mismatch")
    corpus_errors = validate_corpus_files(portable_manifest, corpus)
    if corpus_errors:
        raise ValueError(f"commercial challenge corpus is invalid: {corpus_errors[0]}")
    corpus_cases = {case.id: case for case in corpus.cases}
    document_ids = [case.case_id for case in document.cases]
    if len(document_ids) != len(set(document_ids)) or set(document_ids) != set(corpus_cases):
        raise ValueError("commercial challenge cases do not match its portable corpus")
    inputs = root / "inputs"
    if not inputs.is_dir():
        raise ValueError("commercial challenge inputs directory is missing")
    for challenge_case in document.cases:
        corpus_case = corpus_cases[challenge_case.case_id]
        if (
            challenge_case.family != corpus_case.family
            or challenge_case.expected_scale != corpus_case.expected_scale
            or challenge_case.reference_width != corpus_case.reference_width
            or challenge_case.reference_height != corpus_case.reference_height
        ):
            raise ValueError(
                f"commercial challenge case contract mismatch: {challenge_case.case_id}"
            )
        input_name = Path(challenge_case.input_file)
        if input_name.name != challenge_case.input_file:
            raise ValueError(f"invalid challenge input name: {challenge_case.input_file!r}")
        input_path = inputs / input_name
        if input_path.is_symlink() or not input_path.is_file():
            raise ValueError(f"challenge input is not a regular file: {input_name}")
        if sha256_file(input_path) != corpus_case.input_sha256:
            raise ValueError(f"challenge input SHA-256 mismatch: {challenge_case.case_id}")
    return root, portable_manifest, document


def import_commercial_challenge(
    *,
    challenge_directory: Path,
    output_root: Path,
    metadata: CommercialImportMetadata,
) -> tuple[BenchmarkSessionRecord, Path, CommercialImportReceipt]:
    """Validate and import a complete commercial challenge with a replayable receipt."""
    root, corpus_manifest, challenge = _checked_challenge_document(challenge_directory)
    outputs_dir = root / "outputs"
    if not outputs_dir.is_dir():
        raise ValueError("commercial challenge outputs directory is missing")

    receipts: list[CommercialOutputReceipt] = []
    for case in challenge.cases:
        matches = find_results_for_case(outputs_dir, case.case_id)
        if not matches:
            raise FileNotFoundError(f"missing commercial output for case {case.case_id}")
        if len(matches) > 1:
            raise ValueError(
                f"ambiguous commercial outputs for case {case.case_id}: "
                f"{[path.name for path in matches]}"
            )
        output_path = matches[0]
        output_stat = output_path.lstat()
        if output_path.is_symlink() or not output_path.is_file():
            raise ValueError(f"commercial output is not a regular file: {output_path.name}")
        if output_stat.st_size > 2 * 1024 * 1024 * 1024:
            raise ValueError(f"commercial output exceeds 2 GiB: {output_path.name}")
        output_meta = inspect_image(output_path)
        if (output_meta.display_width, output_meta.display_height) != (
            case.reference_width,
            case.reference_height,
        ):
            raise ValueError(
                f"commercial output geometry mismatch for {case.case_id}: "
                f"{output_meta.display_width}x{output_meta.display_height} != "
                f"{case.reference_width}x{case.reference_height}"
            )
        receipts.append(
            CommercialOutputReceipt(
                case_id=case.case_id,
                output_file=output_path.name,
                sha256=output_meta.sha256,
                width=output_meta.display_width,
                height=output_meta.display_height,
                mode=output_meta.mode,
                bit_depth=output_meta.bit_depth,
                icc_profile_sha256=output_meta.icc_profile_sha256,
                icc_profile_bytes=output_meta.icc_profile_bytes,
            )
        )

    challenge_path = root / "challenge.json"
    receipt = CommercialImportReceipt(
        challenge_id=challenge.challenge_id,
        challenge_sha256=sha256_file(challenge_path),
        corpus_id=challenge.corpus_id,
        corpus_sha256=challenge.corpus_sha256,
        metadata=metadata,
        outputs=receipts,
    )
    label = (
        f"{metadata.application} {metadata.application_version} · "
        f"{metadata.model_name} · {metadata.preset}"
    )
    session, session_dir = import_external_session(
        corpus_manifest=corpus_manifest,
        results_dir=outputs_dir,
        output_root=output_root,
        label=label,
        application=metadata.application,
        application_version=metadata.application_version,
        model_name=metadata.model_name,
        case_ids=[case.case_id for case in challenge.cases],
        parameters={
            "commercial_challenge_id": challenge.challenge_id,
            "commercial_challenge_sha256": receipt.challenge_sha256,
            "commercial_preset": metadata.preset,
            "commercial_execution_mode": metadata.execution_mode,
            "commercial_output_color_space": metadata.output_color_space,
            **metadata.parameters,
        },
        require_all=True,
    )
    receipt_name = "commercial-import-v1.json"
    challenge_copy_name = "commercial-challenge-v2.json"
    write_json_atomic(session_dir / receipt_name, receipt.model_dump(mode="json"))
    shutil.copy2(challenge_path, session_dir / challenge_copy_name)
    session.artifacts["commercial_import_receipt"] = receipt_name
    session.artifacts["commercial_challenge"] = challenge_copy_name
    session.model_session.update(
        {
            "challenge_id": challenge.challenge_id,
            "commercial_execution_mode": metadata.execution_mode,
            "commercial_preset": metadata.preset,
            "commercial_output_color_space": metadata.output_color_space,
        }
    )
    write_json_atomic(session_dir / "session.json", session.model_dump(mode="json"))
    return session, session_dir, receipt


def import_external_session(
    *,
    corpus_manifest: Path,
    results_dir: Path,
    output_root: Path,
    label: str,
    application: str | None = None,
    application_version: str | None = None,
    model_name: str | None = None,
    case_ids: list[str] | None = None,
    parameters: dict[str, Any] | None = None,
    require_all: bool = False,
) -> tuple[BenchmarkSessionRecord, Path]:
    """Import one image per corpus case into a synthetic benchmark session."""
    corpus_path = corpus_manifest.resolve()
    corpus = load_corpus(corpus_path)
    results_dir = results_dir.resolve()
    if not results_dir.is_dir():
        raise NotADirectoryError(results_dir)

    selected = list(corpus.cases)
    if case_ids:
        wanted = set(case_ids)
        selected = [c for c in corpus.cases if c.id in wanted]
        missing_cases = wanted - {c.id for c in selected}
        if missing_cases:
            raise ValueError(f"Unknown corpus case ids: {sorted(missing_cases)}")

    model_id = f"external-{_slug(model_name or label)}"
    session_id = f"{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}_{model_id}_{uuid.uuid4().hex[:8]}"
    session_dir = output_root.resolve() / session_id
    runs_dir = session_dir / "runs"
    runs_dir.mkdir(parents=True, exist_ok=False)

    importer = ExternalResultImporter()
    results: list[CaseBenchmarkRecord] = []
    imported = 0
    skipped: list[str] = []

    for case in selected:
        result_path = find_result_for_case(results_dir, case.id)
        if result_path is None:
            skipped.append(case.id)
            if require_all:
                raise FileNotFoundError(
                    f"No external result for case {case.id!r} under {results_dir}"
                )
            results.append(
                CaseBenchmarkRecord(
                    case_id=case.id,
                    family=case.family,
                    status=CaseBenchmarkStatus.FAILED,
                    error=f"No matching file for case id under {results_dir}",
                )
            )
            continue

        input_path = case.resolve_input(corpus_path)
        reference_path = case.resolve_reference(corpus_path)
        record, run_directory = importer.import_result(
            source_path=input_path,
            result_path=result_path,
            output_root=runs_dir,
            label=label,
            reference_path=reference_path,
            application=application,
            application_version=application_version,
            model_name=model_name or label,
            parameters={
                **(parameters or {}),
                "import_source_file": result_path.name,
                "corpus_case_id": case.id,
            },
            context={
                "corpus_id": corpus.id,
                "case_id": case.id,
                "family": case.family,
                "recipe_id": case.recipe_id,
            },
        )
        # store run relative to session
        rel = run_directory.relative_to(session_dir)
        # Flatten quality metrics for session aggregate
        qm = {
            key: value
            for key, value in record.quality_metrics.items()
            if not isinstance(value, (dict, list))
        }
        results.append(
            CaseBenchmarkRecord(
                case_id=case.id,
                family=case.family,
                status=CaseBenchmarkStatus.SUCCEEDED,
                run_id=record.run_id,
                run_directory=rel.as_posix(),
                quality_metrics=qm,
                total_seconds=record.timings.total_seconds,
            )
        )
        imported += 1

    if imported == 0:
        shutil.rmtree(session_dir, ignore_errors=True)
        raise RuntimeError(
            f"No external results imported from {results_dir}. "
            f"Expected files named {{case_id}}.png (or _4x / -output). "
            f"Cases looked for: {[c.id for c in selected[:8]]}…"
        )

    session = BenchmarkSessionRecord(
        session_id=session_id,
        created_at=datetime.now(UTC),
        completed_at=datetime.now(UTC),
        model_id=model_id,
        corpus_manifest=str(corpus_path),
        corpus_sha256=sha256_file(corpus_path),
        device="external",
        dtype="external",
        seed=None,
        parameters={
            "label": label,
            "application": application,
            "application_version": application_version,
            "model_name": model_name,
            "import_results_dir": str(results_dir),
            **(parameters or {}),
        },
        selected_families=sorted({c.family for c in selected}),
        selected_cases=[c.id for c in selected],
        results=results,
        model_session={
            "kind": "external-import",
            "label": label,
            "imported_cases": imported,
            "skipped_cases": skipped,
        },
    )
    session_path = session_dir / "session.json"
    write_json_atomic(session_path, session.model_dump(mode="json"))
    artifacts = write_benchmark_exports(session_dir, session)
    session.artifacts.update(artifacts)
    # HTML report stub note
    (session_dir / "IMPORT_NOTES.txt").write_text(
        (
            f"External import session for {label!r}\n"
            f"Application: {application or 'n/a'} {application_version or ''}\n"
            f"Results dir: {results_dir}\n"
            f"Imported: {imported} · skipped: {len(skipped)}\n"
            f"Skipped case ids: {', '.join(skipped) if skipped else '(none)'}\n"
            "Inference cannot be re-executed inside Raster_Upscale.\n"
        ),
        encoding="utf-8",
    )
    session.artifacts["import_notes"] = "IMPORT_NOTES.txt"
    write_json_atomic(session_path, session.model_dump(mode="json"))
    return session, session_dir


def export_commercial_challenge(
    *,
    corpus_manifest: Path,
    output_directory: Path,
    case_ids: list[str] | None = None,
    overwrite: bool = False,
) -> Path:
    """Create a portable, path-safe corpus subset for an external app to upscale offline."""
    corpus_path = corpus_manifest.resolve()
    corpus = load_corpus(corpus_path)
    out = output_directory.resolve()
    if out.exists() and any(out.iterdir()):
        if not overwrite:
            raise FileExistsError(f"Challenge directory not empty: {out}")
        shutil.rmtree(out)
    selected = list(corpus.cases)
    if case_ids:
        wanted = set(case_ids)
        selected = [c for c in corpus.cases if c.id in wanted]
        missing = wanted - {case.id for case in selected}
        if missing:
            raise ValueError(f"Unknown corpus case ids: {sorted(missing)}")
    if not selected:
        raise ValueError("Commercial challenge requires at least one corpus case")

    inputs_dir = out / "inputs"
    protocol_dir = out / "protocol"
    inputs_dir.mkdir(parents=True)
    protocol_dir.mkdir()

    selected_families = {case.family for case in selected}
    portable_corpus = corpus.model_copy(
        update={
            "families": [family for family in corpus.families if family in selected_families],
            "cases": selected,
        }
    )
    portable_manifest = protocol_dir / "corpus.json"
    save_corpus(portable_manifest, portable_corpus)

    manifest_cases: list[CommercialChallengeCase] = []
    for case in selected:
        src = case.resolve_input(corpus_path)
        dest = inputs_dir / f"{case.id}{src.suffix.lower() or '.png'}"
        shutil.copy2(src, dest)

        for relative, artifact in (
            (case.input_path, src),
            (case.reference_path, case.resolve_reference(corpus_path)),
        ):
            protocol_artifact = protocol_dir / Path(relative)
            protocol_artifact.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(artifact, protocol_artifact)

        manifest_cases.append(
            CommercialChallengeCase(
                case_id=case.id,
                family=case.family,
                input_file=dest.name,
                expected_output_names=[
                    f"{case.id}.png",
                    f"{case.id}_4x.png",
                    f"{case.id}-output.png",
                ],
                expected_scale=case.expected_scale,
                reference_width=case.reference_width,
                reference_height=case.reference_height,
            )
        )

    source_corpus_sha256 = sha256_file(corpus_path)
    portable_corpus_sha256 = sha256_file(portable_manifest)
    challenge_seed = f"{portable_corpus_sha256}:{','.join(case.id for case in selected)}"
    challenge_id = hashlib.sha256(challenge_seed.encode()).hexdigest()
    challenge = CommercialChallengeDocument(
        challenge_id=challenge_id,
        corpus_id=corpus.id,
        corpus_sha256=portable_corpus_sha256,
        source_corpus_sha256=source_corpus_sha256,
        cases=manifest_cases,
        instructions="Put upscaled images in outputs/ named {case_id}.png",
    )

    readme = """# Challenge externe Raster Upscale

Ce dossier est autonome et reste hors ligne.

1. Ouvrir chaque fichier de `inputs/` dans Topaz, Adobe, Upscayl ou une autre app.
2. Agrandir selon `challenge.json` (généralement ×4), sans recadrage.
3. Noter l’app, sa version, le modèle et le preset utilisés.
4. Enregistrer chaque résultat dans `outputs/` sous le nom `{case_id}.png`.
5. Dans l’app macOS, utiliser « Reprendre les résultats dans le Lab » et renseigner aussi le mode
   local/cloud ainsi que l’espace couleur de sortie. En CLI, utiliser `import-challenge`.

L’import refuse les sorties manquantes, ambiguës ou de mauvaise géométrie. Il écrit un reçu
`commercial-import-v1` avec les empreintes, dimensions, profondeur et profil ICC détecté de chaque
sortie. Ce reçu ne vaut ni vote humain ni preuve de supériorité.

Le protocole compare la qualité des sorties. Les durées et la mémoire restent propres à chaque
machine : ce paquet ne revendique aucune équité de performances entre Mac, RTX ou autre matériel.

Le dossier n’inclut aucune image utilisateur, aucun résultat existant, aucun chemin absolu et
aucune identité de machine. Raster Upscale ne contacte pas les applications tierces.
"""
    (out / "README.md").write_text(readme, encoding="utf-8")
    (out / "outputs").mkdir(exist_ok=True)
    (out / "outputs" / ".gitkeep").write_text("", encoding="utf-8")
    write_json_atomic(out / "challenge.json", challenge.model_dump(mode="json"))
    return out
