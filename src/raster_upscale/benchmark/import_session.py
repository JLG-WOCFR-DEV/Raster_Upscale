"""Assemble a benchmark session from external commercial upscaler outputs.

Used to put Topaz / Adobe / Upscayl / etc. into the same protocol as lab engines.
"""

from __future__ import annotations

import hashlib
import re
import shutil
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from raster_upscale.benchmark.schema import (
    BenchmarkSessionRecord,
    CaseBenchmarkRecord,
    CaseBenchmarkStatus,
)
from raster_upscale.benchmark.summary import write_benchmark_exports
from raster_upscale.corpus.repository import load_corpus, save_corpus
from raster_upscale.image.io import sha256_file
from raster_upscale.runs.importer import ExternalResultImporter
from raster_upscale.storage import write_json_atomic

_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"}


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CommercialChallengeCase(_StrictModel):
    case_id: str
    family: str
    input_file: str
    expected_output_names: list[str] = Field(min_length=1)
    expected_scale: float = Field(gt=0)
    reference_width: int = Field(gt=0)
    reference_height: int = Field(gt=0)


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
    challenge_id: str
    corpus_id: str
    corpus_manifest: Literal["protocol/corpus.json"] = "protocol/corpus.json"
    corpus_sha256: str
    source_corpus_sha256: str
    cases: list[CommercialChallengeCase] = Field(min_length=1)
    instructions: str
    privacy: CommercialChallengePrivacy = Field(default_factory=CommercialChallengePrivacy)
    comparison_scope: CommercialChallengeScope = Field(default_factory=CommercialChallengeScope)


def _slug(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9-]+", "-", value).strip("-").lower()
    return slug[:48] or "external"


def find_result_for_case(results_dir: Path, case_id: str) -> Path | None:
    """Match ``case_id.png``, ``case_id_4x.png``, ``case_id-output.png``, etc."""
    results_dir = results_dir.resolve()
    candidates = [
        results_dir / f"{case_id}.png",
        results_dir / f"{case_id}.jpg",
        results_dir / f"{case_id}.jpeg",
        results_dir / f"{case_id}_4x.png",
        results_dir / f"{case_id}-4x.png",
        results_dir / f"{case_id}_output.png",
        results_dir / f"{case_id}-output.png",
        results_dir / f"{case_id}_upscaled.png",
    ]
    for path in candidates:
        if path.is_file():
            return path
    # loose match: any file whose stem starts with case_id
    for path in sorted(results_dir.iterdir()):
        if not path.is_file() or path.suffix.lower() not in _IMAGE_SUFFIXES:
            continue
        stem = path.stem.lower()
        if stem == case_id.lower() or stem.startswith(case_id.lower() + "_") or stem.startswith(
            case_id.lower() + "-"
        ):
            return path
    return None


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
    session_id = (
        f"{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}_{model_id}_{uuid.uuid4().hex[:8]}"
    )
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
5. Réimporter ensuite `outputs/` avec le manifeste `protocol/corpus.json`.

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
