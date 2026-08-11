from __future__ import annotations

import csv
import json
import runpy
from pathlib import Path

import pytest

from raster_upscale.benchmark.runner import BenchmarkRunner
from raster_upscale.corpus.generate import generate_smoke_corpus
from raster_upscale.metrics.ranking import (
    RankingSessionIndex,
    load_ranked_runs,
    pairwise_wins,
    write_ranking_artifacts,
)

_ROOT = Path(__file__).parents[1]
_SCRIPTS = _ROOT / "scripts" / "metrics"
_GOLDEN = Path(__file__).parent / "fixtures" / "ranking-v1" / "aggregate-golden.json"


def test_all_rankers_preserve_golden_aggregation_contract() -> None:
    rows = _golden_rows()
    actual = {}
    for name in (
        "ocr",
        "annotation_ocr",
        "face",
        "face_artifact",
        "redgradation",
        "roi",
        "lpips",
    ):
        module = runpy.run_path(str(_SCRIPTS / f"{name}_rank_sessions.py"))
        actual[name] = module["_aggregate"](rows)

    expected = json.loads(_GOLDEN.read_text(encoding="utf-8"))
    assert actual == expected


def test_lpips_ranker_uses_run_metrics_not_session_aggregate(tmp_path: Path) -> None:
    _, corpus = generate_smoke_corpus(
        tmp_path / "corpus",
        seed=19,
        cases_per_family=1,
        include_technical=False,
    )
    session, directory = BenchmarkRunner().run(
        corpus_manifest=corpus,
        model_id="lanczos",
        output_root=tmp_path / "benchmarks",
        device="cpu",
        dtype="uint8",
        seed=42,
        parameters={},
        limit=1,
    )
    result = session.results[0]
    run = load_ranked_runs(directory)[0].run
    expected_psnr = run.quality_metrics["reference_psnr_db"]
    session_payload = json.loads((directory / "session.json").read_text(encoding="utf-8"))
    session_payload["results"][0]["quality_metrics"]["reference_psnr_db"] = -999
    (directory / "session.json").write_text(
        json.dumps(session_payload),
        encoding="utf-8",
    )
    module = runpy.run_path(str(_SCRIPTS / "lpips_rank_sessions.py"))

    rows = module["_load_rows"](directory)

    assert rows[0]["case_id"] == result.case_id
    assert rows[0]["reference_psnr_db"] == expected_psnr
    assert rows[0]["reference_psnr_db"] != -999


def test_ranking_session_index_accepts_historical_minimal_session() -> None:
    session = RankingSessionIndex.model_validate(
        {
            "session_id": "historical-session",
            "model_id": "lanczos",
            "parameters": {},
            "completed_at": "2026-01-01T00:00:00Z",
            "results": [],
        }
    )

    assert session.schema_version is None
    assert session.document_type == "benchmark-session"

    with pytest.raises(ValueError, match="less than or equal to 5"):
        RankingSessionIndex.model_validate(
            {
                "schema_version": 6,
                "session_id": "future-session",
                "model_id": "lanczos",
                "results": [],
            }
        )


def test_ranked_run_loader_rejects_session_run_join_mismatch(tmp_path: Path) -> None:
    _, corpus = generate_smoke_corpus(
        tmp_path / "corpus",
        seed=23,
        cases_per_family=1,
        include_technical=False,
    )
    _, directory = BenchmarkRunner().run(
        corpus_manifest=corpus,
        model_id="lanczos",
        output_root=tmp_path / "benchmarks",
        device="cpu",
        dtype="uint8",
        seed=42,
        parameters={},
        limit=1,
    )
    payload = json.loads((directory / "session.json").read_text(encoding="utf-8"))
    payload["results"][0]["family"] = "wrong-family"
    (directory / "session.json").write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="disagrees with run case/family"):
        load_ranked_runs(directory)


def test_ranked_run_rejects_artifact_outside_run_directory(tmp_path: Path) -> None:
    _, corpus = generate_smoke_corpus(
        tmp_path / "corpus",
        seed=29,
        cases_per_family=1,
        include_technical=False,
    )
    _, directory = BenchmarkRunner().run(
        corpus_manifest=corpus,
        model_id="lanczos",
        output_root=tmp_path / "benchmarks",
        device="cpu",
        dtype="uint8",
        seed=42,
        parameters={},
        limit=1,
    )
    ranked = load_ranked_runs(directory)[0]

    with pytest.raises(ValueError, match="artifact escapes"):
        ranked.resolve_artifact("../../outside.png")


def test_shared_pairwise_and_artifact_writer_are_deterministic(tmp_path: Path) -> None:
    rows = [
        {"label": "b", "case_id": "one", "score": 2.0},
        {"label": "a", "case_id": "one", "score": 1.0},
        {"label": "a", "case_id": "two", "score": 3.0},
        {"label": "b", "case_id": "two", "score": 3.0},
    ]
    pairwise = pairwise_wins(
        rows,
        metric="score",
        identity=("case_id",),
        direction="lower",
    )
    report = {"schema_version": 1, "summary": {"pairwise": pairwise}, "rows": rows}

    markdown_path = write_ranking_artifacts(
        tmp_path,
        stem="fixture-rank",
        report=report,
        rows=rows,
        markdown="# Fixture\n",
    )

    assert pairwise == [{"a": "a", "b": "b", "a_wins": 1, "b_wins": 0, "ties": 1, "n": 2}]
    assert json.loads((tmp_path / "fixture-rank.json").read_text()) == report
    with (tmp_path / "fixture-rank.csv").open(newline="", encoding="utf-8") as handle:
        assert list(csv.DictReader(handle)) == [
            {"case_id": row["case_id"], "label": row["label"], "score": str(row["score"])}
            for row in rows
        ]
    assert markdown_path.read_text(encoding="utf-8") == "# Fixture\n"


def _golden_rows() -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    values = {
        "a": [("c1", 0.125, 0.875), ("c2", 0.375, 0.625)],
        "b": [("c1", 0.25, 0.75), ("c2", 0.3125, 0.625)],
    }
    for label, items in values.items():
        for index, (case_id, lower, higher) in enumerate(items, start=1):
            rows.append(
                {
                    "label": label,
                    "case_id": case_id,
                    "view": "full",
                    "roi_id": "face",
                    "scale": index * 2,
                    "ocr_cer": lower,
                    "ocr_wer": lower + 0.125,
                    "ocr_reference_chars": 100,
                    "ocr_cer_gt": lower,
                    "ocr_wer_gt": lower + 0.125,
                    "face_cosine_similarity": higher,
                    "face_l2_distance": 1 - higher,
                    "face_art_index": lower,
                    "face_art_residual_hf": lower + 0.0625,
                    "face_art_oversharpen": lower + 0.125,
                    "face_art_oversmooth": lower + 0.1875,
                    "face_art_chroma_mae": lower + 0.25,
                    "redgrad_input_mae_rgb": lower,
                    "redgrad_input_ssim": higher,
                    "redgrad_input_mae_std": lower / 8,
                    "redgrad_ref_mae_rgb": lower + 0.25,
                    "reference_lpips_alex": lower,
                    "reference_dists": lower + 0.0625,
                    "reference_ssim": higher,
                    "reference_psnr_db": 20 + higher,
                }
            )
    return rows
