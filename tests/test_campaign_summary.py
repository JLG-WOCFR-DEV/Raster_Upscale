"""Campaign SUMMARY writer."""

from __future__ import annotations

import json
from pathlib import Path

from raster_upscale.campaign.summary import write_campaign_summary


def test_write_campaign_summary(tmp_path: Path) -> None:
    (tmp_path / "scoreboard").mkdir()
    (tmp_path / "scoreboard" / "scoreboard.json").write_text(
        json.dumps(
            {
                "seedvr2_vs_lanczos": {
                    "lpips-dists-ssim-psnr": {
                        "seed_wins": 10,
                        "lanczos_wins": 0,
                        "ties": 0,
                        "n": 10,
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    (tmp_path / "matrix-slice").mkdir()
    (tmp_path / "matrix-slice" / "matrix-slice.json").write_text(
        json.dumps(
            {
                "slices": [
                    {
                        "judge": "paddleocr-cer",
                        "metric_key": "ocr_cer",
                        "by_scale": [
                            {
                                "group": 2,
                                "seed_wins": 0,
                                "lanczos_wins": 4,
                                "ties": 0,
                                "n": 4,
                                "verdict": "lanczos",
                            },
                            {
                                "group": 4,
                                "seed_wins": 4,
                                "lanczos_wins": 0,
                                "ties": 0,
                                "n": 4,
                                "verdict": "seedvr2-q8",
                            },
                        ],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    path = write_campaign_summary(
        tmp_path,
        campaign_id="demo",
        sessions={"lanczos": "/tmp/a", "seed": "/tmp/b"},
        judge_results={"lpips": {"ok": True, "output_dir": "/tmp/lpips"}},
    )
    text = path.read_text(encoding="utf-8")
    assert "seedvr2-q8" in text
    assert "OCR by scale" in text
    assert "engine-selection" in text
