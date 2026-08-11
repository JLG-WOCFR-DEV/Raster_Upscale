from __future__ import annotations

from pathlib import Path

import typer

from raster_upscale.cli_support import (
    emit_machine_result,
    exit_with_error,
    resolve_cli_conflict,
)
from raster_upscale.conflicts import ConflictPolicy
from raster_upscale.evaluation.builder import (
    EvaluationBuilder,
    EvaluationError,
    validate_evaluation_directory,
)
from raster_upscale.evaluation.summary import SubmissionError, summarize_submissions

evaluation_app = typer.Typer(no_args_is_help=True)


@evaluation_app.command("create")
def create_evaluation(
    session: list[Path] = typer.Option(
        ...,
        "--session",
        exists=True,
        file_okay=False,
        dir_okay=True,
        readable=True,
        help="Repeat for each completed benchmark session to compare.",
    ),
    output: Path = typer.Option(Path("evaluations/blind-ab"), "--output", "-o"),
    random_seed: int = typer.Option(20260803, "--seed"),
    locale: str = typer.Option("fr", "--locale", help="Viewer language: fr or en."),
    question: list[str] | None = typer.Option(
        None,
        "--question",
        help="Repeatable question id: fidelity, detail, artifacts, overall.",
    ),
    family: list[str] | None = typer.Option(None, "--family"),
    case: list[str] | None = typer.Option(None, "--case"),
    full: bool = typer.Option(True, "--full/--no-full"),
    rois: bool = typer.Option(True, "--rois/--no-rois"),
    max_pairs_per_case: int | None = typer.Option(
        None,
        "--max-pairs-per-case",
        min=1,
    ),
    overwrite: bool = typer.Option(False, "--overwrite"),
    on_conflict: ConflictPolicy = typer.Option(ConflictPolicy.FAIL, "--on-conflict"),
) -> None:
    """Create a portable, deterministic blind A/B evaluation from benchmark sessions."""
    try:
        resolution = resolve_cli_conflict(output, on_conflict, overwrite=overwrite)
        if resolution.skipped:
            typer.echo(f"Skipped existing evaluation: {resolution.destination}")
            return
        evaluation, directory = EvaluationBuilder().create(
            session_directories=session,
            output_directory=resolution.destination,
            random_seed=random_seed,
            locale=locale,
            question_ids=question or None,
            families=family or None,
            case_ids=case or None,
            include_full=full,
            include_rois=rois,
            max_pairs_per_case=max_pairs_per_case,
            overwrite=resolution.overwrites,
        )
    except (EvaluationError, OSError, ValueError) as exc:
        typer.echo(f"Evaluation creation failed: {exc}", err=True)
        raise typer.Exit(2) from exc
    typer.echo(f"Evaluation: {evaluation.evaluation_id}")
    typer.echo(f"Items:      {len(evaluation.items)}")
    typer.echo(f"Viewer:     {directory / evaluation.artifacts['viewer']}")
    typer.echo(f"Package:    {directory / evaluation.artifacts['evaluator_package']}")
    typer.echo(f"Answer key: {directory / evaluation.artifacts['answer_key']}")


@evaluation_app.command("validate")
def validate_evaluation(
    directory: Path = typer.Argument(
        ..., exists=True, file_okay=False, dir_okay=True, readable=True
    ),
) -> None:
    """Validate evaluation schemas, candidate mappings, images, hashes, and dimensions."""
    errors = validate_evaluation_directory(directory)
    if errors:
        for error in errors:
            typer.echo(f"- {error}", err=True)
        raise typer.Exit(1)
    typer.echo(f"Evaluation is valid: {directory.resolve()}")


@evaluation_app.command("summarize")
def summarize_evaluation(
    directory: Path = typer.Option(
        ...,
        "--evaluation",
        exists=True,
        file_okay=False,
        dir_okay=True,
        readable=True,
    ),
    votes: list[Path] = typer.Option(
        ...,
        "--votes",
        exists=True,
        file_okay=True,
        dir_okay=False,
        readable=True,
        help="Repeat for every exported evaluator JSON file.",
    ),
    output: Path = typer.Option(Path("evaluation-summary"), "--output", "-o"),
    overwrite: bool = typer.Option(False, "--overwrite"),
    on_conflict: ConflictPolicy = typer.Option(ConflictPolicy.FAIL, "--on-conflict"),
    as_json: bool = typer.Option(False, "--json", help="Emit a machine-result envelope."),
) -> None:
    """Reveal the answer key and aggregate exported blind-evaluation votes."""
    try:
        resolution = resolve_cli_conflict(output, on_conflict, overwrite=overwrite)
        if resolution.skipped:
            if as_json:
                emit_machine_result(
                    "evaluation.summarize",
                    {"skipped": True, "destination": str(resolution.destination)},
                )
            else:
                typer.echo(f"Skipped existing summary: {resolution.destination}")
            return
        summary, destination = summarize_submissions(
            evaluation_directory=directory,
            submission_paths=votes,
            output_directory=resolution.destination,
            overwrite=resolution.overwrites,
        )
    except (SubmissionError, OSError, ValueError) as exc:
        exit_with_error(
            as_json=as_json,
            command="evaluation.summarize",
            code="evaluation.configuration",
            message=str(exc),
            exit_code=2,
        )
    if as_json:
        emit_machine_result(
            "evaluation.summarize",
            {
                "evaluation_id": summary["evaluation_id"],
                "submission_count": summary["submission_count"],
                "destination": str(destination),
                "artifacts": {
                    "report": str(destination / "evaluation-summary.html"),
                    "json": str(destination / "evaluation-summary.json"),
                    "csv": str(destination / "evaluation-summary.csv"),
                },
            },
        )
        return
    typer.echo(f"Evaluation:  {summary['evaluation_id']}")
    typer.echo(f"Submissions:{summary['submission_count']:>4}")
    typer.echo(f"Report:      {destination / 'evaluation-summary.html'}")
    typer.echo(f"JSON:        {destination / 'evaluation-summary.json'}")
    typer.echo(f"CSV:         {destination / 'evaluation-summary.csv'}")
