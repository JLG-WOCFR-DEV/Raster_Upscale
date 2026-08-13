from __future__ import annotations

from pathlib import Path

import typer

from raster_upscale.bundles.archive import extract_untrusted_zip
from raster_upscale.cli_support import resolve_cli_conflict
from raster_upscale.conflicts import ConflictPolicy
from raster_upscale.corpus.degradation_matrix import (
    DEFAULT_JPEG_QUALITIES,
    DEFAULT_SCALES,
    DEFAULT_SOURCE_CASES,
    generate_degradation_matrix_corpus,
)
from raster_upscale.corpus.distribution import (
    DEFAULT_SPEC_PATH,
    generate_degradation_distribution_corpus,
)
from raster_upscale.corpus.generate import generate_smoke_corpus
from raster_upscale.corpus.repository import CorpusError, load_corpus, validate_corpus_files
from raster_upscale.corpus.scanned_forms import (
    FUNSD_DEFAULT_URL,
    generate_scanned_forms_corpus,
)
from raster_upscale.corpus.xfund_forms import generate_xfund_fr_corpus

corpus_app = typer.Typer(no_args_is_help=True)


@corpus_app.command("generate-smoke")
def generate_smoke(
    output: Path = typer.Option(Path("corpus/smoke-v0.2"), "--output", "-o"),
    seed: int = typer.Option(20260802, "--seed"),
    cases_per_family: int = typer.Option(4, "--cases-per-family", min=1),
    technical: bool = typer.Option(True, "--technical/--no-technical"),
    overwrite: bool = typer.Option(False, "--overwrite"),
    on_conflict: ConflictPolicy = typer.Option(ConflictPolicy.FAIL, "--on-conflict"),
) -> None:
    """Generate the deterministic synthetic smoke corpus."""
    try:
        resolution = resolve_cli_conflict(output, on_conflict, overwrite=overwrite)
        if resolution.skipped:
            typer.echo(f"Skipped existing corpus: {resolution.destination}")
            return
        manifest, manifest_path = generate_smoke_corpus(
            resolution.destination,
            seed=seed,
            cases_per_family=cases_per_family,
            include_technical=technical,
            overwrite=resolution.overwrites,
        )
    except (OSError, ValueError) as exc:
        typer.echo(f"Corpus generation failed: {exc}", err=True)
        raise typer.Exit(2) from exc
    typer.echo(f"Corpus: {manifest.id}")
    typer.echo(f"Cases:  {len(manifest.cases)}")
    typer.echo(f"Manifest: {manifest_path}")
    typer.echo(f"Gallery:  {manifest_path.parent / 'index.html'}")


@corpus_app.command("import-funsd")
def import_funsd(
    output: Path = typer.Option(Path("corpus/scanned-forms-v1"), "--output", "-o"),
    cache: Path = typer.Option(
        Path(".cache/external-datasets"),
        "--cache",
        help="FUNSD zip / extract cache",
    ),
    funsd_root: Path | None = typer.Option(
        None, "--funsd-root", help="Existing FUNSD extract (skip download)"
    ),
    limit: int = typer.Option(12, "--limit", min=1, help="Number of FUNSD pages"),
    scale: list[int] | None = typer.Option(None, "--scale", help="Repeatable; default 2 4"),
    jpeg: list[int] | None = typer.Option(None, "--jpeg", help="Repeatable; default 50"),
    seed: int = typer.Option(20260805, "--seed"),
    overwrite: bool = typer.Option(False, "--overwrite"),
    on_conflict: ConflictPolicy = typer.Option(ConflictPolicy.FAIL, "--on-conflict"),
    download: bool = typer.Option(True, "--download/--no-download"),
) -> None:
    """Import FUNSD scanned forms into a lab corpus (research / non-commercial)."""
    try:
        resolution = resolve_cli_conflict(output, on_conflict, overwrite=overwrite)
        if resolution.skipped:
            typer.echo(f"Skipped existing corpus: {resolution.destination}")
            return
        root = funsd_root
        if root is None:
            cache = cache.resolve()
            cache.mkdir(parents=True, exist_ok=True)
            zip_path = cache / "funsd.zip"
            extract_root = cache / "funsd"
            if download and not zip_path.is_file():
                import urllib.request

                typer.echo(f"Downloading FUNSD from {FUNSD_DEFAULT_URL}")
                urllib.request.urlretrieve(FUNSD_DEFAULT_URL, zip_path)  # noqa: S310
            if not extract_root.exists() or not any(extract_root.rglob("*.png")):
                if not zip_path.is_file():
                    typer.echo(f"Missing {zip_path}; use --download", err=True)
                    raise typer.Exit(2)
                if extract_root.exists():
                    import shutil

                    shutil.rmtree(extract_root)
                extract_untrusted_zip(zip_path, extract_root)
            root = extract_root
        manifest, manifest_path, provenance = generate_scanned_forms_corpus(
            resolution.destination,
            funsd_root=root,
            limit=limit,
            scales=tuple(scale) if scale else (2, 4),
            jpeg_qualities=tuple(jpeg) if jpeg else (50,),
            seed=seed,
            overwrite=resolution.overwrites,
        )
    except (OSError, ValueError, FileNotFoundError) as exc:
        typer.echo(f"FUNSD import failed: {exc}", err=True)
        raise typer.Exit(2) from exc
    typer.echo(f"Corpus:     {manifest.id}")
    typer.echo(f"Cases:      {len(manifest.cases)}")
    typer.echo(f"Pages:      {provenance['pages_selected']}")
    typer.echo(f"Manifest:   {manifest_path}")
    typer.echo(f"Provenance: {manifest_path.parent / 'PROVENANCE.json'}")
    typer.echo("Licence: research/educational/non-commercial — see LICENSE_NOTE.txt")


@corpus_app.command("import-xfund-fr")
def import_xfund_fr(
    output: Path = typer.Option(Path("corpus/scanned-forms-fr-v1"), "--output", "-o"),
    images_dir: Path = typer.Option(
        Path(".cache/external-datasets/xfund-fr/val"),
        "--images-dir",
        help="Directory of fr_val_*.jpg",
    ),
    annotations: Path = typer.Option(
        Path(".cache/external-datasets/xfund-fr.val.json"),
        "--annotations",
        help="XFUND fr.val.json",
    ),
    limit: int = typer.Option(8, "--limit", min=1),
    scale: list[int] | None = typer.Option(None, "--scale"),
    jpeg: list[int] | None = typer.Option(None, "--jpeg"),
    seed: int = typer.Option(20260805, "--seed"),
    overwrite: bool = typer.Option(False, "--overwrite"),
    on_conflict: ConflictPolicy = typer.Option(ConflictPolicy.FAIL, "--on-conflict"),
) -> None:
    """Import XFUND French validation forms into a lab corpus (research)."""
    try:
        resolution = resolve_cli_conflict(output, on_conflict, overwrite=overwrite)
        if resolution.skipped:
            typer.echo(f"Skipped existing corpus: {resolution.destination}")
            return
        manifest, manifest_path, provenance = generate_xfund_fr_corpus(
            resolution.destination,
            images_dir=images_dir,
            annotations_json=annotations,
            limit=limit,
            scales=tuple(scale) if scale else (2, 4),
            jpeg_qualities=tuple(jpeg) if jpeg else (50,),
            seed=seed,
            overwrite=resolution.overwrites,
        )
    except (OSError, ValueError, RuntimeError) as exc:
        typer.echo(f"XFUND-FR import failed: {exc}", err=True)
        raise typer.Exit(2) from exc
    typer.echo(f"Corpus:     {manifest.id}")
    typer.echo(f"Cases:      {len(manifest.cases)}")
    typer.echo(f"Pages:      {provenance['pages_selected']}")
    typer.echo(f"Manifest:   {manifest_path}")
    typer.echo(f"Provenance: {manifest_path.parent / 'PROVENANCE.json'}")


@corpus_app.command("generate-degradation-matrix")
def generate_degradation_matrix(
    output: Path = typer.Option(
        Path("corpus/degradation-matrix-v1"),
        "--output",
        "-o",
    ),
    source_corpus: Path = typer.Option(
        Path("corpus/smoke-v0.2/corpus.json"),
        "--source-corpus",
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
    ),
    case: list[str] | None = typer.Option(
        None,
        "--case",
        help="Source case id from the smoke corpus (repeatable). Default: 4 text + 2 portrait.",
    ),
    scale: list[int] | None = typer.Option(
        None, "--scale", help="Downsample factor (repeatable). Default: 2 4."
    ),
    jpeg: list[int] | None = typer.Option(
        None, "--jpeg", help="JPEG quality (repeatable). Default: 30 50 70."
    ),
    seed: int = typer.Option(20260804, "--seed"),
    overwrite: bool = typer.Option(False, "--overwrite"),
    on_conflict: ConflictPolicy = typer.Option(ConflictPolicy.FAIL, "--on-conflict"),
) -> None:
    """Generate a controlled scale × JPEG degradation matrix corpus."""
    try:
        resolution = resolve_cli_conflict(output, on_conflict, overwrite=overwrite)
        if resolution.skipped:
            typer.echo(f"Skipped existing corpus: {resolution.destination}")
            return
        manifest, manifest_path = generate_degradation_matrix_corpus(
            resolution.destination,
            source_corpus=source_corpus,
            source_case_ids=tuple(case) if case else DEFAULT_SOURCE_CASES,
            scales=tuple(scale) if scale else DEFAULT_SCALES,
            jpeg_qualities=tuple(jpeg) if jpeg else DEFAULT_JPEG_QUALITIES,
            seed=seed,
            overwrite=resolution.overwrites,
        )
    except (OSError, ValueError, CorpusError) as exc:
        typer.echo(f"Degradation matrix generation failed: {exc}", err=True)
        raise typer.Exit(2) from exc
    typer.echo(f"Corpus:   {manifest.id}")
    typer.echo(f"Cases:    {len(manifest.cases)}")
    typer.echo(f"Families: {', '.join(manifest.families)}")
    typer.echo(f"Manifest: {manifest_path}")


@corpus_app.command("generate-degradation-distribution")
def generate_degradation_distribution(
    output: Path = typer.Option(
        Path("corpus/degradation-distribution-v1"),
        "--output",
        "-o",
    ),
    spec: Path = typer.Option(
        DEFAULT_SPEC_PATH,
        "--spec",
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
        help="Versioned distribution spec YAML.",
    ),
    source_corpus: Path = typer.Option(
        Path("corpus/smoke-v0.2/corpus.json"),
        "--source-corpus",
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
    ),
    seed: int | None = typer.Option(
        None,
        "--seed",
        help="Override the spec seed. Omit to use the frozen spec seed.",
    ),
    overwrite: bool = typer.Option(False, "--overwrite"),
    on_conflict: ConflictPolicy = typer.Option(ConflictPolicy.FAIL, "--on-conflict"),
) -> None:
    """Generate the versioned composed degradation-distribution corpus."""
    try:
        resolution = resolve_cli_conflict(output, on_conflict, overwrite=overwrite)
        if resolution.skipped:
            typer.echo(f"Skipped existing corpus: {resolution.destination}")
            return
        manifest, manifest_path = generate_degradation_distribution_corpus(
            resolution.destination,
            source_corpus=source_corpus,
            spec_path=spec,
            seed=seed,
            overwrite=resolution.overwrites,
        )
    except (OSError, ValueError, CorpusError) as exc:
        typer.echo(f"Degradation distribution generation failed: {exc}", err=True)
        raise typer.Exit(2) from exc
    typer.echo(f"Corpus:   {manifest.id}")
    typer.echo(f"Cases:    {len(manifest.cases)}")
    typer.echo(f"Families: {', '.join(manifest.families)}")
    typer.echo(f"Created:  {manifest.created_at.isoformat()}")
    typer.echo(f"Manifest: {manifest_path}")
    typer.echo(f"Holdout:  {manifest_path.parent / 'holdout.json'} (final-test-only, unused)")


@corpus_app.command("validate")
def validate_corpus(
    manifest_path: Path = typer.Argument(
        ..., exists=True, file_okay=True, dir_okay=False, readable=True
    ),
) -> None:
    """Validate corpus schema, file hashes, dimensions and ROIs."""
    try:
        manifest = load_corpus(manifest_path)
        errors = validate_corpus_files(manifest_path.resolve(), manifest)
    except (CorpusError, OSError) as exc:
        typer.echo(f"Corpus validation failed: {exc}", err=True)
        raise typer.Exit(2) from exc
    if errors:
        for error in errors:
            typer.echo(f"- {error}", err=True)
        raise typer.Exit(1)
    typer.echo(f"Validated {len(manifest.cases)} cases in '{manifest.id}'.")
