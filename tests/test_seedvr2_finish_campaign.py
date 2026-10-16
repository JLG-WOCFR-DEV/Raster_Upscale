from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from PIL import Image

from scripts.creative_detail.plan_campaign import PILOTS, sha256_file
from scripts.creative_detail.seedvr2_finish import build_reader as reader
from scripts.creative_detail.seedvr2_finish import run


def test_four_pairs_keep_original_source_and_fixed_output_rois(tmp_path, monkeypatch):
    images = tmp_path / "inputs"
    images.mkdir()
    source = Image.new("RGB", (64, 64), "red")
    output = Image.new("RGB", (128, 128), "blue")
    source.save(images / "source.png")
    output.save(images / "output.png")
    base = SimpleNamespace(
        run_id="synthetic-base",
        artifacts={"input_normalized": "source.png", "output": "output.png"},
    )
    # A wrong use of F's input_normalized would fail rather than silently show SeedVR2 as source.
    finish = SimpleNamespace(
        run_id="synthetic-finish",
        artifacts={"input_normalized": "missing.png", "output": "output.png"},
    )
    roi = {"id": "eyes-lashes", "x": 12, "y": 20, "width": 40, "height": 18}
    plan = {"arms": [{"runs": [{"case_id": c, "rois": [roi]} for c in PILOTS]}]}
    monkeypatch.setattr(
        reader, "load_runs", lambda *_: (plan, {("A", c): (images, base) for c in PILOTS})
    )
    monkeypatch.setattr(
        reader, "validated_runs", lambda *_: {("F", c): (images, finish) for c in PILOTS}
    )
    (tmp_path / "execution.json").write_text('{"scope":"synthetic test only"}')
    dest = tmp_path / "reader"
    reader.build(tmp_path, tmp_path, tmp_path, dest)
    study = json.loads((dest / "reader-1/study.json").read_text())
    key = json.loads((dest / "operator-only/answer-key.json").read_text())["readers"]["reader-1"]
    assert len(study["items"]) == len(key) == 4
    assert {i["case_id"] for i in study["items"]} == set(PILOTS)
    for prefix in ("hr", "lr"):
        assert sum(k["left"] == "F" for k in key.values() if k["case_id"].startswith(prefix)) == 1
    for item in study["items"]:
        with Image.open(dest / "reader-1" / item["source"]) as image:
            assert image.tobytes() == source.tobytes()
        with Image.open(dest / "reader-1" / item["rois"][0]["left"]) as image:
            assert image.size == (40, 18)
            assert image.tobytes() == output.crop((12, 20, 52, 38)).tobytes()
    assert not list((dest / "reader-1").rglob("*answer-key*"))
    assert not list(dest.rglob("*.zip"))


def test_changed_source_stops_without_inference_or_retry(tmp_path, monkeypatch):
    class NoInference:
        def __init__(self, **kwargs):
            pass

        def run(self, **kwargs):
            pytest.fail("changed source must not be run")

    monkeypatch.setattr(run, "RunOrchestrator", NoInference)
    monkeypatch.setattr(run, "worker_interpreter", lambda _: "unused")
    source = tmp_path / "source.png"
    Image.new("RGB", (256, 256)).save(source)
    plan = {
        "campaign_id": "test",
        "runs": [
            {"run_id": "F/hr-01", "input_path": str(source), "input_sha256": "0" * 64},
            {"run_id": "F/hr-02", "input_path": str(source), "input_sha256": sha256_file(source)},
        ],
    }
    (tmp_path / "plan.json").write_text(json.dumps(plan))
    with pytest.raises(ValueError, match="input changed"):
        run.execute(plan, tmp_path, "mps")
    result = json.loads((tmp_path / "execution.json").read_text())
    assert result["status"] == "incomplete"
    assert [r["status"] for r in result["runs"]] == ["failed", "pending"]
