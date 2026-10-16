from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.creative_detail.run_pilots import checked_path, run_campaign, sha256_file


def test_corpus_bytes_and_symlink_escape_are_rejected(tmp_path: Path) -> None:
    root = tmp_path / "corpus"
    root.mkdir()
    outside = tmp_path / "outside.png"
    outside.write_bytes(b"original")
    (root / "linked.png").symlink_to(outside)
    with pytest.raises(ValueError, match="path/hash mismatch"):
        checked_path(root, "linked.png", sha256_file(outside))
    image = root / "input.png"
    image.write_bytes(b"original")
    digest = sha256_file(image)
    image.write_bytes(b"changed")
    with pytest.raises(ValueError, match="path/hash mismatch"):
        checked_path(root, "input.png", digest)


def campaign_fixture(tmp_path: Path) -> tuple[dict, Path]:
    source = tmp_path / "input.png"
    source.write_bytes(b"fixture passed to fake runner only")
    row = {
        "run_id": "A/lr-01",
        "arm_id": "A",
        "case_id": "lr-01",
        "input_path": source.name,
        "input_sha256": sha256_file(source),
        "reference_path": None,
        "reference_sha256": None,
        "model": "fake",
        "device": "cpu",
        "dtype": "uint8",
        "seed": 17,
        "params": {},
        "stratum": "native_lr",
        "rois": [],
    }
    return {
        "campaign_id": "test",
        "corpus_sha256": "0" * 64,
        "arms": [{"runs": [row, {**row, "run_id": "A/lr-02", "case_id": "lr-02"}]}],
    }, tmp_path / "corpus.json"


def test_native_lr_stays_without_reference_and_existing_output_is_refused(tmp_path: Path) -> None:
    plan, corpus = campaign_fixture(tmp_path)
    calls = []

    def run(**kwargs):
        calls.append(kwargs)
        assert kwargs["reference_path"] is None
        assert kwargs["seed"] == 17
        directory = kwargs["output_root"] / "run"
        directory.mkdir(parents=True)
        (directory / "run.json").write_text('{"status":"succeeded"}')
        return SimpleNamespace(status="succeeded"), directory

    output = tmp_path / "results"
    report = run_campaign(plan, corpus, output, {"fake": None}, SimpleNamespace(run=run))
    assert report["status"] == "succeeded"
    assert len(calls) == 2
    assert report["quality_assessed"] is False
    with pytest.raises(FileExistsError):
        run_campaign(plan, corpus, output, {"fake": None}, SimpleNamespace(run=run))
    assert len(calls) == 2


def test_failed_run_stops_without_retry_and_preserves_pending_rows(tmp_path: Path) -> None:
    plan, corpus = campaign_fixture(tmp_path)
    calls = []

    def run(**kwargs):
        calls.append(kwargs)
        raise RuntimeError("technical failure")

    output = tmp_path / "failed"
    with pytest.raises(RuntimeError, match="technical failure"):
        run_campaign(plan, corpus, output, {"fake": None}, SimpleNamespace(run=run))
    report = json.loads((output / "execution.json").read_text())
    assert report["status"] == "incomplete"
    assert [row["status"] for row in report["runs"]] == ["failed", "pending"]
    assert len(calls) == 1
