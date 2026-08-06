"""Unit tests for lab scoreboard consolidation (no heavy deps)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "metrics" / "lab_scoreboard.py"


def _write_rank(path: Path, *, judge: str, pairwise: list[dict], ranking: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "judge": judge,
                "note": f"test {judge}",
                "summary": {"ranking": ranking, "pairwise": pairwise},
                "rows": [],
            }
        ),
        encoding="utf-8",
    )


def test_scoreboard_rolls_up_seedvr2_vs_lanczos(tmp_path: Path) -> None:
    ocr = tmp_path / "ocr" / "ocr-rank.json"
    lpips = tmp_path / "lpips" / "lpips-rank.json"
    _write_rank(
        ocr,
        judge="paddleocr-cer",
        ranking=[
            {"label": "mflux-seedvr2-3b-q8@aaaa", "n": 2, "mean_cer": 0.1},
            {"label": "lanczos@bbbb", "n": 2, "mean_cer": 0.3},
        ],
        pairwise=[
            {
                "a": "lanczos@bbbb",
                "b": "mflux-seedvr2-3b-q8@aaaa",
                "a_wins": 0,
                "b_wins": 5,
                "ties": 1,
                "n": 6,
            }
        ],
    )
    _write_rank(
        lpips,
        judge="lpips-dists-ssim-psnr",
        ranking=[
            {"label": "mflux-seedvr2-3b-q8@aaaa", "n": 3, "mean_lpips": 0.05},
            {"label": "lanczos@bbbb", "n": 3, "mean_lpips": 0.4},
        ],
        pairwise=[
            {
                "a": "lanczos@bbbb",
                "b": "mflux-seedvr2-3b-q8@aaaa",
                "a_wins": 0,
                "b_wins": 3,
                "ties": 0,
                "n": 3,
            }
        ],
    )
    out = tmp_path / "board"
    proc = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--report",
            str(ocr),
            "--report",
            str(lpips),
            "--output",
            str(out),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    assert (out / "scoreboard.json").is_file()
    assert (out / "scoreboard.md").is_file()
    board = json.loads((out / "scoreboard.json").read_text(encoding="utf-8"))
    assert board["kind"] == "lab-auto-scoreboard"
    assert len(board["judges"]) == 2
    ocr_duel = board["seedvr2_vs_lanczos"]["paddleocr-cer"]
    assert ocr_duel["seed_wins"] == 5
    assert ocr_duel["lanczos_wins"] == 0
    assert ocr_duel["ties"] == 1
    assert "seedvr2-q8" in proc.stdout or "Seed wins" in proc.stdout


def test_scoreboard_face_judge_higher_is_better(tmp_path: Path) -> None:
    face = tmp_path / "face-rank.json"
    _write_rank(
        face,
        judge="facenet-cosine",
        ranking=[{"label": "mflux-seedvr2-3b-q8@x", "n": 1, "mean_cosine": 0.9}],
        pairwise=[
            {
                "a": "lanczos@y",
                "b": "mflux-seedvr2-3b-q8@x",
                "a_wins": 0,
                "b_wins": 2,
                "ties": 0,
                "n": 2,
            }
        ],
    )
    out = tmp_path / "board"
    subprocess.run(
        [sys.executable, str(SCRIPT), "--report", str(face), "--output", str(out)],
        check=True,
        capture_output=True,
        text=True,
    )
    board = json.loads((out / "scoreboard.json").read_text(encoding="utf-8"))
    assert board["judges"][0]["lower_is_better"] is False
