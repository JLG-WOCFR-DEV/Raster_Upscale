from pathlib import Path

import pytest

from scripts.generate_cli_help_snapshots import canonicalize_help, render_help


def _render_help(command: str):
    return render_help(command)


def test_audition_help_matches_public_snapshot() -> None:
    result = _render_help("audition")
    expected = (
        Path(__file__).with_name("golden").joinpath("audition-help.txt").read_text(encoding="utf-8")
    )

    assert result.exit_code == 0
    assert canonicalize_help(result.stdout) == expected


def test_models_help_matches_public_snapshot() -> None:
    result = _render_help("models")
    expected = (
        Path(__file__).with_name("golden").joinpath("models-help.txt").read_text(encoding="utf-8")
    )

    assert result.exit_code == 0
    assert canonicalize_help(result.stdout) == expected


def test_recipe_help_matches_public_snapshot() -> None:
    result = _render_help("recipe")
    expected = (
        Path(__file__).with_name("golden").joinpath("recipe-help.txt").read_text(encoding="utf-8")
    )

    assert result.exit_code == 0
    assert canonicalize_help(result.stdout) == expected


def test_bundle_help_matches_public_snapshot() -> None:
    result = _render_help("bundle")
    expected = (
        Path(__file__).with_name("golden").joinpath("bundle-help.txt").read_text(encoding="utf-8")
    )

    assert result.exit_code == 0
    assert canonicalize_help(result.stdout) == expected


def test_evaluation_help_matches_public_snapshot() -> None:
    result = _render_help("evaluation")
    expected = (
        Path(__file__)
        .with_name("golden")
        .joinpath("evaluation-help.txt")
        .read_text(encoding="utf-8")
    )

    assert result.exit_code == 0
    assert canonicalize_help(result.stdout) == expected


def test_session_help_matches_public_snapshot() -> None:
    result = _render_help("session")
    expected = (
        Path(__file__).with_name("golden").joinpath("session-help.txt").read_text(encoding="utf-8")
    )

    assert result.exit_code == 0
    assert canonicalize_help(result.stdout) == expected


def test_export_help_matches_public_snapshot() -> None:
    result = _render_help("export")
    expected = (
        Path(__file__).with_name("golden").joinpath("export-help.txt").read_text(encoding="utf-8")
    )

    assert result.exit_code == 0
    assert canonicalize_help(result.stdout) == expected


def test_corpus_help_matches_public_snapshot() -> None:
    result = _render_help("corpus")
    expected = (
        Path(__file__).with_name("golden").joinpath("corpus-help.txt").read_text(encoding="utf-8")
    )

    assert result.exit_code == 0
    assert canonicalize_help(result.stdout) == expected


def test_batch_help_matches_public_snapshot() -> None:
    result = _render_help("batch")
    expected = (
        Path(__file__).with_name("golden").joinpath("batch-help.txt").read_text(encoding="utf-8")
    )

    assert result.exit_code == 0
    assert canonicalize_help(result.stdout) == expected


def test_benchmark_help_matches_public_snapshot() -> None:
    result = _render_help("benchmark")
    expected = (
        Path(__file__)
        .with_name("golden")
        .joinpath("benchmark-help.txt")
        .read_text(encoding="utf-8")
    )

    assert result.exit_code == 0
    assert canonicalize_help(result.stdout) == expected


def test_campaign_help_matches_public_snapshot() -> None:
    result = _render_help("campaign")
    expected = (
        Path(__file__).with_name("golden").joinpath("campaign-help.txt").read_text(encoding="utf-8")
    )

    assert result.exit_code == 0
    assert canonicalize_help(result.stdout) == expected


def test_judge_help_matches_public_snapshot() -> None:
    result = _render_help("judge")
    expected = (
        Path(__file__).with_name("golden").joinpath("judge-help.txt").read_text(encoding="utf-8")
    )

    assert result.exit_code == 0
    assert canonicalize_help(result.stdout) == expected


def test_runtime_help_matches_public_snapshot() -> None:
    result = _render_help("runtime")
    expected = (
        Path(__file__).with_name("golden").joinpath("runtime-help.txt").read_text(encoding="utf-8")
    )
    assert result.exit_code == 0
    assert canonicalize_help(result.stdout) == expected


def test_help_canonicalization_is_independent_of_box_style_and_width() -> None:
    rounded = (
        "╭─ Options ────────────────────────────────────────────────────────────────────╮\n"
        "│ --help          Show this message and exit.                                  │\n"
        "╰──────────────────────────────────────────────────────────────────────────────╯\n"
    )
    square = (
        "┌─ Options ───────────────────────────────────────────────────────────────────┐\n"
        "│ --help          Show this message and exit.                                 │\n"
        "└─────────────────────────────────────────────────────────────────────────────┘\n"
    )

    assert canonicalize_help(rounded) == canonicalize_help(square)
    assert canonicalize_help(rounded) == (
        "┌─ Options ─┐\n│ --help          Show this message and exit. │\n└─┘\n"
    )


@pytest.mark.parametrize("no_color", [None, "1"])
def test_help_snapshot_is_independent_of_terminal_color_policy(
    monkeypatch: pytest.MonkeyPatch,
    no_color: str | None,
) -> None:
    if no_color is None:
        monkeypatch.delenv("NO_COLOR", raising=False)
    else:
        monkeypatch.setenv("NO_COLOR", no_color)
    expected = (
        Path(__file__).with_name("golden").joinpath("models-help.txt").read_text(encoding="utf-8")
    )

    result = _render_help("models")

    assert result.exit_code == 0
    assert canonicalize_help(result.stdout) == expected
