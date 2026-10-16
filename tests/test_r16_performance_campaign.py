from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from raster_upscale.corpus.repository import load_corpus, validate_corpus_files
from raster_upscale.image.io import sha256_file
from raster_upscale.measurement import r16_campaign
from raster_upscale.storage import write_json_atomic


def test_r16_corpus_is_deterministic_rgb8_with_explicit_x2_geometry(tmp_path: Path) -> None:
    first = r16_campaign.build_corpus(tmp_path / "first")
    second = r16_campaign.build_corpus(tmp_path / "second")
    assert first.read_bytes() == second.read_bytes()
    manifest = load_corpus(first)
    assert validate_corpus_files(first, manifest) == []
    assert [
        (case.id, case.input_width, case.reference_width, case.expected_scale)
        for case in manifest.cases
    ] == [
        ("r16-output-1024", 512, 1024, 2.0),
        ("r16-output-2048", 1024, 2048, 2.0),
        ("r16-output-4096", 2048, 4096, 2.0),
    ]
    from PIL import Image

    for case in manifest.cases:
        with Image.open(case.resolve_input(first)) as image:
            assert image.mode == "RGB"
            assert image.info["icc_profile"]


def test_r16_order_and_budgets_match_the_preregistration(tmp_path: Path) -> None:
    rows = r16_campaign.cases(tmp_path / "corpus.json", tmp_path)
    assert [(row["model"], row["output_size"], row["budget_seconds"]) for row in rows] == [
        ("lanczos", 1024, 120),
        ("mflux-seedvr2-3b", 1024, 900),
        ("lanczos", 2048, 120),
        ("mflux-seedvr2-3b", 2048, 1800),
        ("lanczos", 4096, 120),
        ("mflux-seedvr2-3b", 4096, 3600),
    ]
    assert sum(row["budget_seconds"] for row in rows) == 6660
    assert all(row["argv"][row["argv"].index("--warmup") + 1] == "1" for row in rows)
    assert all(row["argv"][row["argv"].index("--repeats") + 1] == "3" for row in rows)
    assert "--model-path" not in rows[1]["argv"]


def test_r16_refuses_a_manifest_different_from_the_frozen_preparation(tmp_path: Path) -> None:
    path = tmp_path / "campaign.json"
    path.write_text("{}")
    with pytest.raises(ValueError, match="différent du verrou préparé"):
        r16_campaign.run(path, "a" * 64)


def test_preparation_produces_a_reviewable_manifest_without_starting_measurements(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    protocol = tmp_path / "docs/r16/R16-04a-protocole-perf.md"
    protocol.parent.mkdir(parents=True)
    protocol.write_text("frozen protocol")
    monkeypatch.setattr(
        r16_campaign, "_git", lambda root, *args: "" if args[0] == "status" else "f" * 40
    )
    monkeypatch.setattr(r16_campaign.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(r16_campaign.platform, "machine", lambda: "arm64")
    monkeypatch.setattr(r16_campaign, "_foreign_inference_pids", lambda: [])
    monkeypatch.setattr(
        r16_campaign,
        "_runtime",
        lambda root: {
            "python": "/managed/python",
            "active": {"license_set_sha256": r16_campaign.RUNTIME_ACCEPTED},
        },
    )
    monkeypatch.setattr(r16_campaign, "_weights", lambda root: [])
    monkeypatch.setattr(r16_campaign, "macos_pressure_level", lambda: 1)

    def corpus(directory: Path) -> Path:
        directory.mkdir()
        path = directory / "corpus.json"
        path.write_text("{}")
        return path

    monkeypatch.setattr(r16_campaign, "build_corpus", corpus)

    def command(*args: str) -> str:
        if "doctor" in args:
            return "{}"
        if "hw.memsize" in args:
            return str(24 * 1024**3)
        return "AC Power"

    monkeypatch.setattr(r16_campaign, "_command", command)

    def licence(url: str, **kwargs: object) -> io.BytesIO:
        assert url == r16_campaign.LICENSE_URL
        assert kwargs["context"] is not None
        return io.BytesIO(b"Apache License\nVersion 2.0\nTest notice")

    monkeypatch.setattr(r16_campaign.urllib.request, "urlopen", licence)

    def no_inference(**kwargs: object) -> dict:
        raise AssertionError("prepare must never launch an inference")

    monkeypatch.setattr(r16_campaign, "run_timed_process", no_inference)
    path = r16_campaign.prepare(tmp_path, tmp_path / "prepared")
    manifest = json.loads(path.read_text())
    assert manifest["source_commit"] == "f" * 40
    assert manifest["maximum_inferences"] == 30
    assert manifest["environment_overrides"]["HF_HUB_OFFLINE"] == "1"
    assert manifest["rss_limit_bytes"] == 24 * 1024**3 * 80 // 100
    assert (path.parent / "CADRE_CAMPAGNE.md").is_file()
    assert not (path.parent / "campaign-results.json").exists()


def test_r16_never_launches_a_larger_seedvr2_case_after_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "campaign.json"
    cases = r16_campaign.cases(tmp_path / "corpus.json", tmp_path)
    write_json_atomic(
        path,
        {
            "repository": str(tmp_path),
            "cases": cases,
            "environment_overrides": {},
            "rss_limit_bytes": 1000,
        },
    )
    monkeypatch.setattr(r16_campaign, "verify_ready_manifest", lambda manifest: None)
    monkeypatch.setattr(r16_campaign, "_foreign_inference_pids", lambda: [])
    monkeypatch.setattr(r16_campaign, "_command", lambda *args: "AC Power")
    monkeypatch.setattr(r16_campaign, "macos_pressure_level", lambda: 1)
    executed = []

    def attempt(**kwargs: object) -> dict[str, object]:
        argv = kwargs["argv"]
        assert isinstance(argv, list)
        model = argv[argv.index("--model") + 1]
        executed.append(model)
        return {"status": "stopped" if model != "lanczos" else "succeeded"}

    monkeypatch.setattr(r16_campaign, "run_timed_process", attempt)
    r16_campaign.run(path, sha256_file(path))
    result = json.loads((tmp_path / "campaign-results.json").read_text())
    assert executed == ["lanczos", "mflux-seedvr2-3b", "lanczos", "lanczos"]
    assert [row["status"] for row in result["rows"]] == [
        "succeeded",
        "stopped",
        "succeeded",
        "not_executed_after_seedvr2_stop",
        "succeeded",
        "not_executed_after_seedvr2_stop",
    ]
    with pytest.raises(FileExistsError, match="aucune relance automatique"):
        r16_campaign.run(path, sha256_file(path))
