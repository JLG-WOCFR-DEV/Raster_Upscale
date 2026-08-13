"""Matrix slice report unit tests."""

from __future__ import annotations

import json
import runpy
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "metrics" / "matrix_slice_report.py"


def test_matrix_slice_uses_registered_primary_metric() -> None:
    module = runpy.run_path(str(SCRIPT))

    assert module["_metric_from_judge"]("face-artifact-index") == (
        "face_art_index",
        True,
    )


def test_matrix_slice_ocr_cells(tmp_path: Path) -> None:
    rank = {
        "schema_version": 1,
        "judge": "paddleocr-cer",
        "summary": {},
        "rows": [
            {
                "label": "mflux-seedvr2-3b-q8@aaa",
                "case_id": "text-ui-document-01-s2-j30",
                "view": "full",
                "ocr_cer": 0.2,
                "ocr_reference_chars": 100,
            },
            {
                "label": "lanczos@bbb",
                "case_id": "text-ui-document-01-s2-j30",
                "view": "full",
                "ocr_cer": 0.1,
                "ocr_reference_chars": 100,
            },
            {
                "label": "mflux-seedvr2-3b-q8@aaa",
                "case_id": "text-ui-document-01-s4-j30",
                "view": "full",
                "ocr_cer": 0.3,
                "ocr_reference_chars": 100,
            },
            {
                "label": "lanczos@bbb",
                "case_id": "text-ui-document-01-s4-j30",
                "view": "full",
                "ocr_cer": 0.8,
                "ocr_reference_chars": 100,
            },
        ],
    }
    path = tmp_path / "ocr-rank.json"
    path.write_text(json.dumps(rank), encoding="utf-8")
    out = tmp_path / "out"
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "--rank", str(path), "--output", str(out), "--full-view-only"],
        check=True,
        capture_output=True,
        text=True,
    )
    assert (out / "matrix-slice.md").is_file()
    data = json.loads((out / "matrix-slice.json").read_text(encoding="utf-8"))
    cells = {c["cell"]: c for c in data["slices"][0]["cells"]}
    assert cells["s2-j30"]["verdict"] == "lanczos"
    assert cells["s4-j30"]["verdict"] == "seedvr2-q8"
    assert data["schema_version"] == 2
    assert "s2-j30" in proc.stdout
    worst = data["slices"][0]["worst_decile"]["overall"]
    assert worst["lanczos"]["n"] >= 1
    assert worst["seedvr2-q8"]["n"] >= 1


def test_matrix_slice_distribution_strata(tmp_path: Path) -> None:
    rank = {
        "schema_version": 1,
        "judge": "paddleocr-cer",
        "summary": {},
        "rows": [
            {
                "label": "mflux-seedvr2-3b-q8@aaa",
                "case_id": "text-ui-document-01-s2-sevmild-m1",
                "view": "full",
                "ocr_cer": 0.4,
                "ocr_reference_chars": 100,
            },
            {
                "label": "lanczos@bbb",
                "case_id": "text-ui-document-01-s2-sevmild-m1",
                "view": "full",
                "ocr_cer": 0.1,
                "ocr_reference_chars": 100,
            },
            {
                "label": "mflux-seedvr2-3b-q8@aaa",
                "case_id": "portrait-01-s4-sevsevere-m1",
                "view": "full",
                "ocr_cer": 0.2,
                "ocr_reference_chars": 100,
            },
            {
                "label": "lanczos@bbb",
                "case_id": "portrait-01-s4-sevsevere-m1",
                "view": "full",
                "ocr_cer": 0.9,
                "ocr_reference_chars": 100,
            },
        ],
    }
    path = tmp_path / "ocr-rank.json"
    path.write_text(json.dumps(rank), encoding="utf-8")
    out = tmp_path / "out"
    subprocess.run(
        [sys.executable, str(SCRIPT), "--rank", str(path), "--output", str(out), "--full-view-only"],
        check=True,
        capture_output=True,
        text=True,
    )
    data = json.loads((out / "matrix-slice.json").read_text(encoding="utf-8"))
    slice_block = data["slices"][0]
    cells = {cell["cell"]: cell for cell in slice_block["cells"]}
    assert cells["s2-sevmild"]["verdict"] == "lanczos"
    assert cells["s4-sevsevere"]["verdict"] == "seedvr2-q8"
    by_severity = {item["group"]: item for item in slice_block["by_severity"]}
    assert by_severity["mild"]["verdict"] == "lanczos"
    assert by_severity["severe"]["verdict"] == "seedvr2-q8"
    by_family = {item["group"]: item for item in slice_block["by_family"]}
    assert by_family["text-ui-document"]["verdict"] == "lanczos"
    assert by_family["portrait"]["verdict"] == "seedvr2-q8"
    assert slice_block["worst_decile"]["by_stratum"]
