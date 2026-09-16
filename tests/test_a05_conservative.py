from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from raster_upscale.campaign.a05_conservative import (
    A05_CANDIDATES,
    A05Cell,
    A05HostSnapshot,
    decide_conservative_admission,
    unobserved_hybrid_cells,
)
from raster_upscale.campaign.io import load_campaign
from raster_upscale.corpus.hybrid_rois import REQUIRED_ROLE_IDS

ROOT = Path(__file__).resolve().parents[1]


def _snapshot(**overrides: object) -> A05HostSnapshot:
    payload = {
        "observed_at": "2026-09-16T07:56:46Z",
        "os": "Darwin",
        "machine": "arm64",
        "cuda_available": False,
        "mps_available": False,
        "realplksr_asset": "verified",
        "realesrgan_asset": "missing",
        "paddleocr_ready": False,
        "performance_envelope_measured": False,
        "cells": unobserved_hybrid_cells(ocr_ready=False),
    }
    payload.update(overrides)
    return A05HostSnapshot.model_validate(payload)


def _complete_cells() -> list[A05Cell]:
    return [
        A05Cell(role_id=role_id, scale=scale, observed=True, judges_missing=[])
        for role_id in REQUIRED_ROLE_IDS
        for scale in (2, 4)
    ]


def test_this_host_is_preuves_insuffisantes_without_reusing_r4() -> None:
    decision = decide_conservative_admission(_snapshot())
    assert decision.outcome == "preuves-insuffisantes"
    assert decision.texte_admitted is False
    assert decision.ranking_published is False
    assert decision.r4_numbers_reused is False
    assert decision.automatic_admission is False
    assert decision.candidate_ids == A05_CANDIDATES
    assert any("lashes×2" in cell for cell in decision.missing_cells)
    assert any("PaddleOCR" in reason for reason in decision.reasons)
    assert any("Real-ESRGAN" in reason for reason in decision.reasons)
    encoded = decision.model_dump_json().lower()
    assert "27,590" not in encoded
    assert "psnr" not in encoded
    assert decision.ranking_published is False
    assert len(unobserved_hybrid_cells(ocr_ready=False)) == len(REQUIRED_ROLE_IDS) * 2


def test_snapshot_cannot_reuse_r4_numbers() -> None:
    with pytest.raises(ValidationError):
        _snapshot(r4_numbers_reused=True)


def test_photo_look_does_not_admit_texte_even_when_cells_exist() -> None:
    decision = decide_conservative_admission(
        _snapshot(
            cuda_available=True,
            mps_available=False,
            realesrgan_asset="verified",
            paddleocr_ready=True,
            performance_envelope_measured=True,
            document_worse_than_lanczos=False,
            cells=_complete_cells(),
        )
    )
    assert decision.outcome == "preuves-insuffisantes"
    assert decision.texte_admitted is False
    assert decision.automatic_admission is False
    assert decision.missing_cells == []
    assert any("human fidelity" in reason for reason in decision.reasons)


def test_complete_document_loss_is_a_rejection_not_a_mean() -> None:
    decision = decide_conservative_admission(
        _snapshot(
            cuda_available=True,
            realesrgan_asset="verified",
            paddleocr_ready=True,
            performance_envelope_measured=True,
            document_worse_than_lanczos=True,
            cells=_complete_cells(),
        )
    )
    assert decision.outcome == "rejete"
    assert decision.texte_admitted is False
    assert any("Texte cannot be admitted" in reason for reason in decision.reasons)


def test_campaign_omits_scoreboard_and_does_not_add_a_popular_engine() -> None:
    campaign = load_campaign(ROOT / "campaigns" / "a05-conservative-hybrid-v1.yaml")
    assert campaign.id == "a05-conservative-hybrid-v1"
    assert "scoreboard" not in campaign.judges
    models = {item.model for item in campaign.benchmarks}
    assert models == {
        "lanczos",
        "realplksr-nomos-webphoto-4x",
        "realesrgan-x4plus-control",
    }
