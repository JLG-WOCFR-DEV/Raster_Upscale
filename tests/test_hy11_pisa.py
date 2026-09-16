from __future__ import annotations

from pathlib import Path

import pytest

from raster_upscale.campaign.hy11_pisa import (
    HY11_CAMPAIGN_ID,
    HY11_GRID,
    HY11_LASH_CASES,
    HY11_SEEDS_PER_POINT,
    HY11_TEXT_ROLES,
    assert_hy11_campaign,
    hy11_protocol_gate,
)
from raster_upscale.campaign.io import load_campaign
from raster_upscale.campaign.schema import CampaignManifest
from raster_upscale.manifests.repository import ManifestRepository

ROOT = Path(__file__).resolve().parents[1]


def test_grid_is_four_declared_points_not_a_sweep() -> None:
    pairs = [(point.lambda_pix, point.lambda_sem) for point in HY11_GRID]
    assert pairs == [(1.0, 0.5), (1.0, 1.0), (1.0, 1.5), (0.8, 1.0)]
    seeds = [point.seed for point in HY11_GRID]
    assert len(seeds) == len(set(seeds)) == 4
    assert HY11_SEEDS_PER_POINT == 1
    gate = hy11_protocol_gate()
    assert gate["best_of_n"] is False
    assert gate["simple_slider"] is False
    assert gate["inference_in_this_lot"] is False
    assert gate["managed_cache"] is False
    assert gate["a7"]["upstream_license_file"] == "missing-404"
    assert gate["a7"]["checkpoint_sha256"] is None
    assert tuple(gate["text_roles"]) == HY11_TEXT_ROLES
    assert tuple(gate["lash_cases"]) == HY11_LASH_CASES


def test_campaign_matches_frozen_grid_without_scoreboard() -> None:
    campaign = load_campaign(ROOT / "campaigns" / "hy11-pisa-lambda-grid-v1.yaml")
    assert campaign.id == HY11_CAMPAIGN_ID
    assert_hy11_campaign(campaign)
    assert "scoreboard" not in campaign.judges
    notes = campaign.notes.lower()
    assert "best-of-n" in notes
    assert "simple" in notes
    assert "404" in notes
    assert "glyph-s6" in notes
    assert "word-funsd" in notes


def test_a7_checkpoint_hash_stays_unresolved() -> None:
    manifest = ManifestRepository().get("pisasr")
    assert manifest.checkpoint is not None
    assert manifest.checkpoint.sha256 is None
    assert manifest.checkpoint.size_bytes is None
    assert manifest.model.native_scales == [4]


def test_extra_lambda_point_is_rejected() -> None:
    campaign = load_campaign(ROOT / "campaigns" / "hy11-pisa-lambda-grid-v1.yaml")
    drifted = CampaignManifest.model_validate(
        {
            **campaign.model_dump(),
            "benchmarks": [
                *campaign.model_dump()["benchmarks"],
                {
                    "id": "pisa-lp1-ls2",
                    "model": "pisasr",
                    "device": "cuda",
                    "dtype": "fp16",
                    "seed": 2026091605,
                    "output_root": "benchmarks/hy11-pisa-lambda/lp1-ls2",
                    "case_ids": ["portrait-01", "portrait-02"],
                    "parameters": {
                        "mode": "adjustable",
                        "lambda_pix": 1.0,
                        "lambda_sem": 2.0,
                        "color_fix": "wavelet",
                    },
                },
            ],
        }
    )
    with pytest.raises(ValueError, match="four declared points"):
        assert_hy11_campaign(drifted)
