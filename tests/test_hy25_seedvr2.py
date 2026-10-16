from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from raster_upscale.campaign.hy25_seedvr2 import (
    HY25_ALLOWED_ISSUES,
    HY25_ARMS,
    HY25_CAMPAIGN_ID,
    HY25_LASH_CASES,
    HY25_MODEL,
    HY25_SEEDS_PER_CELL,
    HY25_TEXT_ROLES,
    Hy25Cell,
    Hy25Decision,
    Hy25HostSnapshot,
    assert_hy25_campaign,
    decide_hy25_chain,
    hy25_protocol_gate,
    unobserved_hy25_cells,
)
from raster_upscale.campaign.io import CampaignError, load_campaign
from raster_upscale.campaign.runner import assert_campaign_run_execute_via, run_campaign_benchmarks
from raster_upscale.campaign.schema import CampaignBenchmark, CampaignManifest
from raster_upscale.corpus.generate import generate_smoke_corpus
from raster_upscale.manifests.repository import ManifestRepository

ROOT = Path(__file__).resolve().parents[1]


def _snapshot(**overrides: object) -> Hy25HostSnapshot:
    payload = {
        "observed_at": "2026-09-16T18:40:00Z",
        "os": "Darwin",
        "machine": "arm64",
        "mlx_available": True,
        "cuda_host_mixed_in": False,
        "seedvr2_asset": "verified",
        "campaign_run_used_for_chain": False,
        "simple_slider_added": False,
        "best_of_n": False,
        "cells": unobserved_hy25_cells(),
    }
    payload.update(overrides)
    return Hy25HostSnapshot.model_validate(payload)


def _complete_cells() -> list[Hy25Cell]:
    return [
        Hy25Cell(role_id=role, arm_id=arm.id, observed=True, judges_missing=[])
        for role in ("lashes", "glyph-s6", "word-funsd")
        for arm in HY25_ARMS
    ]


def test_two_declared_arms_not_a_sweep() -> None:
    arms = [(arm.protocol_arm, arm.protocol_scale, arm.seed) for arm in HY25_ARMS]
    assert arms == [("x4-direct", 4, 2026091605), ("x2-then-x2", 2, 2026091606)]
    assert HY25_ARMS[1].chain_stages == (2, 2)
    assert sum(HY25_ARMS[1].chain_stages or ()) == 4
    assert HY25_SEEDS_PER_CELL == 1
    gate = hy25_protocol_gate()
    assert gate["best_of_n"] is False
    assert gate["simple_slider"] is False
    assert gate["product_admission"] is False
    assert gate["inference_in_this_lot"] is False
    assert gate["mac_duration_is_not_cuda"] is True
    assert gate["forbidden_issue"] == "admis-pour-produit"
    assert tuple(gate["allowed_issues"]) == HY25_ALLOWED_ISSUES
    assert tuple(gate["text_roles"]) == HY25_TEXT_ROLES
    assert tuple(gate["lash_cases"]) == HY25_LASH_CASES
    assert gate["model"] == HY25_MODEL


def test_campaign_matches_frozen_arms_without_scoreboard() -> None:
    campaign = load_campaign(ROOT / "campaigns" / "hy25-seedvr2-2x2-vs-4x-v1.yaml")
    assert campaign.id == HY25_CAMPAIGN_ID
    assert_hy25_campaign(campaign)
    assert "scoreboard" not in campaign.judges
    notes = campaign.notes.lower()
    assert "best-of-n" in notes
    assert "simple" in notes
    assert "16" in notes
    assert "admis pour produit" in notes
    assert "glyph-s6" in notes
    assert "word-funsd" in notes
    assert "reinject" in notes or "réinject" in campaign.notes.lower()


def test_seedvr2_stays_experimental_mlx_native_2_and_4() -> None:
    manifest = ManifestRepository().get("mflux-seedvr2-3b")
    assert manifest.status == "experimental"
    assert manifest.model.native_scales == [2, 3, 4]
    assert manifest.model.deterministic_seed is True


def test_this_lot_is_preuves_insuffisantes_without_inference() -> None:
    decision = decide_hy25_chain(_snapshot())
    assert decision.outcome == "preuves-insuffisantes"
    assert decision.product_admission is False
    assert decision.simple_slider is False
    assert decision.ranking_published is False
    assert decision.issues == []
    assert any("lashes/seedvr2-x4-direct" in cell for cell in decision.missing_cells)
    assert any("word-funsd/seedvr2-x2-then-x2" in cell for cell in decision.missing_cells)
    encoded = decision.model_dump_json()
    assert "admis-pour-produit" not in encoded


def test_chain_worse_is_not_product_admission() -> None:
    decision = decide_hy25_chain(
        _snapshot(
            cells=_complete_cells(),
            useful_gap=True,
            chain_worse_than_direct=True,
        )
    )
    assert decision.outcome == "x2-then-x2-worse"
    assert decision.issues == ["x2-then-x2-worse"]
    assert decision.product_admission is False


def test_no_useful_gap_is_not_product_admission() -> None:
    decision = decide_hy25_chain(
        _snapshot(cells=_complete_cells(), useful_gap=False, chain_worse_than_direct=False)
    )
    assert decision.outcome == "sans-ecart-utile"
    assert decision.product_admission is False


def test_useful_gap_still_requires_human_and_never_admits() -> None:
    decision = decide_hy25_chain(
        _snapshot(cells=_complete_cells(), useful_gap=True, chain_worse_than_direct=False)
    )
    assert decision.outcome == "a-revoir-avec-humain"
    assert decision.product_admission is False
    assert "admis pour produit" in " ".join(decision.reasons)


def test_campaign_run_of_chain_invalidates_the_comparison() -> None:
    decision = decide_hy25_chain(
        _snapshot(
            cells=_complete_cells(),
            campaign_run_used_for_chain=True,
            useful_gap=True,
            chain_worse_than_direct=False,
        )
    )
    assert decision.outcome == "preuves-insuffisantes"
    assert decision.issues == []
    assert any("campaign run" in reason for reason in decision.reasons)


def test_simple_slider_is_rejected_on_the_snapshot() -> None:
    with pytest.raises(ValueError, match="8×/16×"):
        decide_hy25_chain(_snapshot(simple_slider_added=True, cells=_complete_cells()))


def test_decision_cannot_carry_product_admission() -> None:
    payload = decide_hy25_chain(_snapshot()).model_dump()
    payload["product_admission"] = True
    with pytest.raises(ValidationError):
        Hy25Decision.model_validate(payload)


def test_extra_arm_is_rejected() -> None:
    campaign = load_campaign(ROOT / "campaigns" / "hy25-seedvr2-2x2-vs-4x-v1.yaml")
    drifted = CampaignManifest.model_validate(
        {
            **campaign.model_dump(),
            "benchmarks": [
                *campaign.model_dump()["benchmarks"],
                {
                    "id": "seedvr2-x16-product",
                    "model": "mflux-seedvr2-3b",
                    "device": "mlx",
                    "dtype": "fp16",
                    "seed": 2026091607,
                    "output_root": "benchmarks/hy25-seedvr2-2x2-vs-4x/x16",
                    "case_ids": ["portrait-01", "portrait-02"],
                    "parameters": {
                        "softness": 0.0,
                        "quantize_bits": 8,
                        "mlx_cache_limit_gb": 0,
                        "protocol_arm": "x4-direct",
                        "protocol_scale": 16,
                        "execute_via": "campaign-run-honest",
                    },
                },
            ],
        }
    )
    with pytest.raises(ValueError, match="two declared arms"):
        assert_hy25_campaign(drifted)


def test_campaign_run_refuses_the_chain_arm(tmp_path: Path) -> None:
    _, corpus_path = generate_smoke_corpus(
        tmp_path / "corpus",
        cases_per_family=1,
        include_technical=False,
    )
    chain = CampaignBenchmark.model_validate(
        {
            "id": "seedvr2-x2-then-x2",
            "model": "lanczos",
            "device": "cpu",
            "dtype": "uint8",
            "output_root": str(tmp_path / "benchmarks"),
            "limit": 1,
            "parameters": {"execute_via": "two-session-reinject"},
        }
    )
    with pytest.raises(CampaignError, match="two-session reinject"):
        assert_campaign_run_execute_via(chain)

    campaign_path = tmp_path / "campaign.yaml"
    campaign_path.write_text(
        (
            "schema_version: 1\n"
            "id: hy25-runner-guard\n"
            "title: chain arm must not campaign-run\n"
            f"corpus: {corpus_path}\n"
            "benchmarks:\n"
            "  - id: seedvr2-x2-then-x2\n"
            "    model: lanczos\n"
            "    device: cpu\n"
            "    dtype: uint8\n"
            f"    output_root: {tmp_path / 'benchmarks'}\n"
            "    limit: 1\n"
            "    parameters:\n"
            "      execute_via: two-session-reinject\n"
            "judges: [lpips]\n"
            f"evaluation_output: {tmp_path / 'evaluations'}\n"
        ),
        encoding="utf-8",
    )
    with pytest.raises(CampaignError, match="two-session reinject"):
        run_campaign_benchmarks(campaign_path)
