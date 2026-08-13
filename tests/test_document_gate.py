"""Document-gate report: strata only, no global winner."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from raster_upscale.metrics.document_gate import (
    DocumentGateError,
    build_document_gate,
    parse_document_case,
)

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "metrics" / "document_gate_report.py"


def _rank(*rows: dict) -> dict:
    return {"schema_version": 1, "judge": "annotation-ocr-cer", "rows": list(rows)}


def test_parse_real_and_synthetic_case_ids() -> None:
    real = parse_document_case("funsd-0000971160-s2-j50")
    assert real is not None
    assert real["scale"] == 2
    assert real["jpeg"] == 50
    assert real["kind"] == "real"
    synthetic = parse_document_case("text-ui-document-01-s4-sevsevere-m1")
    assert synthetic is not None
    assert synthetic["severity"] == "severe"
    assert synthetic["kind"] == "synthetic"


def test_document_gate_is_stratified_and_forbids_global_winner() -> None:
    paddle = _rank(
        {
            "label": "lanczos@a",
            "case_id": "funsd-0001-s2-j50",
            "ocr_cer_gt": 0.1,
        },
        {
            "label": "mflux-seedvr2-3b-q8@b",
            "case_id": "funsd-0001-s2-j50",
            "ocr_cer_gt": 0.4,
        },
        {
            "label": "native-lr@input",
            "case_id": "funsd-0001-s2-j50",
            "ocr_cer_gt": 0.05,
        },
        {
            "label": "lanczos@a",
            "case_id": "funsd-0001-s4-j50",
            "ocr_cer_gt": 0.8,
        },
        {
            "label": "mflux-seedvr2-3b-q8@b",
            "case_id": "funsd-0001-s4-j50",
            "ocr_cer_gt": 0.2,
        },
        {
            "label": "native-lr@input",
            "case_id": "funsd-0001-s4-j50",
            "ocr_cer_gt": 0.9,
        },
    )
    doctr = _rank(
        {
            "label": "lanczos@a",
            "case_id": "funsd-0001-s2-j50",
            "ocr_cer_gt": 0.12,
        },
        {
            "label": "mflux-seedvr2-3b-q8@b",
            "case_id": "funsd-0001-s2-j50",
            "ocr_cer_gt": 0.41,
        },
        {
            "label": "lanczos@a",
            "case_id": "funsd-0001-s4-j50",
            "ocr_cer_gt": 0.77,
        },
        {
            "label": "mflux-seedvr2-3b-q8@b",
            "case_id": "funsd-0001-s4-j50",
            "ocr_cer_gt": 0.22,
        },
    )
    report = build_document_gate(
        [
            {"language": "en", "ocr": "paddle", "kind": "real", "report": paddle},
            {"language": "en", "ocr": "doctr", "kind": "real", "report": doctr},
        ]
    )
    assert report["global_aggregate_forbidden"] is True
    assert "overall_verdict" not in report
    by_key = {
        (item["ocr"], item["scale"]): item["verdict"] for item in report["strata"]
    }
    assert by_key[("paddle", 2)] == "lanczos"
    assert by_key[("paddle", 4)] == "seedvr2-q8"
    assert by_key[("doctr", 2)] == "lanczos"
    assert by_key[("doctr", 4)] == "seedvr2-q8"
    assert report["schema_version"] == 2
    paddle_x2 = next(
        item for item in report["strata"] if item["ocr"] == "paddle" and item["scale"] == 2
    )
    assert paddle_x2["vs_native_lr"]["lanczos"]["verdict"] == "native-lr"
    paddle_x4 = next(
        item for item in report["strata"] if item["ocr"] == "paddle" and item["scale"] == 4
    )
    assert paddle_x4["vs_native_lr"]["seedvr2-q8"]["verdict"] == "seedvr2-q8"
    assert all(item["agree"] for item in report["ocr_agreement"])


def test_document_gate_cli_refuses_aggregate(tmp_path: Path) -> None:
    rank = tmp_path / "rank.json"
    rank.write_text(json.dumps(_rank()), encoding="utf-8")
    proc = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--source",
            f"language=en,ocr=paddle,path={rank}",
            "--output",
            str(tmp_path / "out"),
            "--aggregate",
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert proc.returncode != 0
    assert "forbids a global aggregate" in proc.stderr + proc.stdout


def test_empty_sources_fail() -> None:
    with pytest.raises(DocumentGateError):
        build_document_gate([])
