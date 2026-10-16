from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from scripts.creative_detail import build_reader as reader
from scripts.creative_detail.build_reader import COMPARISONS, assignments
from scripts.creative_detail.import_votes import (
    CHANGES,
    NOTES,
    PREFERENCES,
    import_votes,
    validate_votes,
)


def ballot() -> tuple[dict, dict]:
    study = {
        "evaluation_id": "synthetic-test",
        "reader_slot": "reader-1",
        "items": [{"pair_id": "p1", "case_id": "hr-01"}],
    }
    votes = {
        "schema": "creative-detail-votes-v1",
        "evaluation_id": "synthetic-test",
        "reader_slot": "reader-1",
        "reader_id": "Test fixture only",
        "locked_at": "2026-09-25T10:00:01Z",
        "answers": [
            {
                "pair_id": "p1",
                "case_id": "hr-01",
                "recorded_at": "2026-09-25T10:00:00Z",
                **dict.fromkeys(PREFERENCES, "tie"),
                **dict.fromkeys(CHANGES, "none"),
                **dict.fromkeys(NOTES, ""),
            }
        ],
    }
    return votes, study


def test_pilot_presentation_is_complete_and_balanced_per_stratum() -> None:
    rows = assignments(2026092506)
    assert len(rows) == len(set(rows)) == 32
    assert rows == assignments(2026092506)
    for a, b in COMPARISONS:
        pairs = [(case, left) for case, left, right in rows if {left, right} == {a, b}]
        assert len(pairs) == 4
        for prefix in ("hr", "lr"):
            assert sum(left == a for case, left in pairs if case.startswith(prefix)) == 1


@pytest.mark.parametrize(
    "field,value",
    [
        ("overall", None),
        ("skin", "skip"),
        ("identity_expression_change_left", "left"),
        ("pair_id", "unknown"),
        ("case_id", "lr-01"),
        ("recorded_at", "2026-09-25T10:00:02Z"),
    ],
)
def test_invalid_or_incomplete_human_ballots_are_rejected(field: str, value: object) -> None:
    votes, study = ballot()
    votes["answers"][0][field] = value
    with pytest.raises(ValueError):
        validate_votes(votes, study)


def test_correction_retains_original_and_rejects_reimport(tmp_path: Path) -> None:
    votes, study = ballot()
    source, spec, ledger = tmp_path / "votes.json", tmp_path / "study.json", tmp_path / "ledger"
    source.write_text(json.dumps(votes))
    spec.write_text(json.dumps(study))
    first = import_votes(source, spec, ledger)
    original = first.read_bytes()
    with pytest.raises(ValueError):
        import_votes(source, spec, ledger)
    votes["answers"][0]["overall"] = "left"
    source.write_text(json.dumps(votes))
    with pytest.raises(ValueError):
        import_votes(source, spec, ledger)
    second = import_votes(source, spec, ledger, first.stem, "Test correction")
    assert first.read_bytes() == original
    assert first != second
    assert json.loads(second.read_text())["supersedes"] == first.stem
    assert len(list(ledger.glob("*.json"))) == 2
    with pytest.raises(ValueError):
        import_votes(source, spec, ledger, first.stem, "Cannot fork history")


def test_second_slot_requires_distinct_reader_identity(tmp_path: Path) -> None:
    votes, study = ballot()
    source, spec, ledger = tmp_path / "votes.json", tmp_path / "study.json", tmp_path / "ledger"
    source.write_text(json.dumps(votes))
    spec.write_text(json.dumps(study))
    import_votes(source, spec, ledger)
    votes["reader_slot"] = study["reader_slot"] = "reader-2"
    source.write_text(json.dumps(votes))
    spec.write_text(json.dumps(study))
    with pytest.raises(ValueError, match="independent reader"):
        import_votes(source, spec, ledger)


def test_reader_keeps_key_and_references_out_and_crops_exact_pixels(
    tmp_path: Path, monkeypatch
) -> None:
    images = tmp_path / "inputs"
    images.mkdir()
    output = Image.new("RGB", (128, 128))
    output.putdata([(x, y, (x + y) % 256) for y in range(128) for x in range(128)])
    output.save(images / "output.png")
    output.resize((64, 64)).save(images / "source.png")
    record = SimpleNamespace(
        run_id="synthetic-contract-test",
        artifacts={"input_normalized": "source.png", "output": "output.png"},
    )
    roi = {"id": "eyes-lashes", "x": 12, "y": 20, "width": 40, "height": 18}
    plan = {
        "corpus_sha256": "0" * 64,
        "arms": [{"runs": [{"case_id": case, "rois": [roi]} for case in reader.PILOTS]}],
    }
    runs = {
        (arm, case): (images, record)
        for pair in COMPARISONS
        for arm in pair
        for case in reader.PILOTS
    }
    monkeypatch.setattr(reader, "load_runs", lambda *_: (plan, runs))
    (tmp_path / "execution.json").write_text('{"scope":"synthetic contract test"}')
    destination = tmp_path / "readers"
    reader.build_readers(tmp_path, tmp_path / "unused.json", destination, 17)
    key = json.loads((destination / "operator-only/answer-key.json").read_text())
    orientations = []
    for slot in ("reader-1", "reader-2"):
        root = destination / slot
        public = (root / "study.json").read_text()
        study = json.loads(public)
        assert len(study["items"]) == 32
        assert not list(root.rglob("*answer-key*"))
        assert not list(root.rglob("*.zip"))
        assert not list(root.rglob("*reference*"))
        assert all(arm not in public for arm in ("C020", "C035", "D020", "D035"))
        mapping = {}
        for pair in key["readers"][slot].values():
            mapping[(pair["case_id"], frozenset((pair["left"], pair["right"])))] = pair["left"]
        orientations.append(mapping)
        for item in study["items"]:
            with Image.open(root / item["rois"][0]["left"]) as image:
                assert image.size == (40, 18)
                assert image.tobytes() == output.crop((12, 20, 52, 38)).tobytes()
    assert orientations[0].keys() == orientations[1].keys()
    assert all(orientations[0][pair] != orientations[1][pair] for pair in orientations[0])
