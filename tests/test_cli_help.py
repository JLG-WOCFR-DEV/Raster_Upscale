from pathlib import Path

from typer.testing import CliRunner

from raster_upscale.cli import app


def test_models_help_matches_public_snapshot() -> None:
    result = CliRunner().invoke(app, ["models", "--help"])
    expected = Path(__file__).with_name("golden").joinpath("models-help.txt").read_text(
        encoding="utf-8"
    )

    assert result.exit_code == 0
    assert result.stdout == expected


def test_recipe_help_matches_public_snapshot() -> None:
    result = CliRunner().invoke(app, ["recipe", "--help"])
    expected = Path(__file__).with_name("golden").joinpath("recipe-help.txt").read_text(
        encoding="utf-8"
    )

    assert result.exit_code == 0
    assert result.stdout == expected


def test_bundle_help_matches_public_snapshot() -> None:
    result = CliRunner().invoke(app, ["bundle", "--help"])
    expected = Path(__file__).with_name("golden").joinpath("bundle-help.txt").read_text(
        encoding="utf-8"
    )

    assert result.exit_code == 0
    assert result.stdout == expected


def test_evaluation_help_matches_public_snapshot() -> None:
    result = CliRunner().invoke(app, ["evaluation", "--help"])
    expected = Path(__file__).with_name("golden").joinpath("evaluation-help.txt").read_text(
        encoding="utf-8"
    )

    assert result.exit_code == 0
    assert result.stdout == expected


def test_session_help_matches_public_snapshot() -> None:
    result = CliRunner().invoke(app, ["session", "--help"])
    expected = Path(__file__).with_name("golden").joinpath("session-help.txt").read_text(
        encoding="utf-8"
    )

    assert result.exit_code == 0
    assert result.stdout == expected


def test_export_help_matches_public_snapshot() -> None:
    result = CliRunner().invoke(app, ["export", "--help"])
    expected = Path(__file__).with_name("golden").joinpath("export-help.txt").read_text(
        encoding="utf-8"
    )

    assert result.exit_code == 0
    assert result.stdout == expected


def test_corpus_help_matches_public_snapshot() -> None:
    result = CliRunner().invoke(app, ["corpus", "--help"])
    expected = Path(__file__).with_name("golden").joinpath("corpus-help.txt").read_text(
        encoding="utf-8"
    )

    assert result.exit_code == 0
    assert result.stdout == expected


def test_batch_help_matches_public_snapshot() -> None:
    result = CliRunner().invoke(app, ["batch", "--help"])
    expected = Path(__file__).with_name("golden").joinpath("batch-help.txt").read_text(
        encoding="utf-8"
    )

    assert result.exit_code == 0
    assert result.stdout == expected


def test_benchmark_help_matches_public_snapshot() -> None:
    result = CliRunner().invoke(app, ["benchmark", "--help"])
    expected = Path(__file__).with_name("golden").joinpath("benchmark-help.txt").read_text(
        encoding="utf-8"
    )

    assert result.exit_code == 0
    assert result.stdout == expected


def test_campaign_help_matches_public_snapshot() -> None:
    result = CliRunner().invoke(app, ["campaign", "--help"])
    expected = Path(__file__).with_name("golden").joinpath("campaign-help.txt").read_text(
        encoding="utf-8"
    )

    assert result.exit_code == 0
    assert result.stdout == expected


def test_judge_help_matches_public_snapshot() -> None:
    result = CliRunner().invoke(app, ["judge", "--help"])
    expected = Path(__file__).with_name("golden").joinpath("judge-help.txt").read_text(
        encoding="utf-8"
    )

    assert result.exit_code == 0
    assert result.stdout == expected
