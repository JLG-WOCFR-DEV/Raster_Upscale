"""HY-11 / PiSA λpix/λsem grid: freeze before any inference."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from raster_upscale.campaign.schema import CampaignManifest

HY11_PROTOCOL = "hy11-pisa-lambda-grid-v1"
HY11_REGISTERED_AT = "2026-09-16"
HY11_CAMPAIGN_ID = "hy11-pisa-lambda-grid-v1"
HY11_MODEL = "pisasr"
HY11_SCALE = 4
HY11_SEEDS_PER_POINT = 1
HY11_LASH_ROLES = ("lashes",)
HY11_LASH_CASES = ("portrait-01", "portrait-02")
HY11_TEXT_ROLES = ("glyph-s6", "word-funsd")
HY11_ADMISSION_STATUS = "research-external-only"


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Hy11GridPoint(StrictModel):
    id: str = Field(pattern=r"^pisa-lp[0-9]+-ls[0-9]+$")
    lambda_pix: float = Field(ge=0.0, le=2.0)
    lambda_sem: float = Field(ge=0.0, le=2.0)
    seed: int


class Hy11A7Exception(StrictModel):
    """Documented A7 hole: hashes and upstream LICENSE remain unresolved."""

    upstream_license_file: Literal["missing-404"] = "missing-404"
    checkpoint_sha256: None = None
    sd21_sha256: None = None
    managed_cache_allowed: Literal[False] = False
    admission_status: Literal["research-external-only"] = "research-external-only"
    owner_contact_deferred: Literal[True] = True
    inference_authorised: Literal[False] = False


HY11_GRID: tuple[Hy11GridPoint, ...] = (
    Hy11GridPoint(id="pisa-lp1-ls05", lambda_pix=1.0, lambda_sem=0.5, seed=2026091601),
    Hy11GridPoint(id="pisa-lp1-ls1", lambda_pix=1.0, lambda_sem=1.0, seed=2026091602),
    Hy11GridPoint(id="pisa-lp1-ls15", lambda_pix=1.0, lambda_sem=1.5, seed=2026091603),
    Hy11GridPoint(id="pisa-lp08-ls1", lambda_pix=0.8, lambda_sem=1.0, seed=2026091604),
)


def a7_exception() -> Hy11A7Exception:
    return Hy11A7Exception()


def assert_hy11_campaign(campaign: CampaignManifest) -> None:
    if campaign.id != HY11_CAMPAIGN_ID:
        raise ValueError(f"HY-11 campaign id drifted: {campaign.id}")
    if "scoreboard" in campaign.judges:
        raise ValueError("HY-11 must not average a scoreboard")
    if len(campaign.benchmarks) != len(HY11_GRID):
        raise ValueError("HY-11 is four declared points, not a sweep")
    seeds: list[int] = []
    for bench, expected in zip(campaign.benchmarks, HY11_GRID, strict=True):
        if bench.id != expected.id:
            raise ValueError(f"HY-11 point id drifted: {bench.id}")
        if bench.model != HY11_MODEL:
            raise ValueError("HY-11 does not add a popular engine")
        if bench.device != "cuda":
            raise ValueError("HY-11 host is CUDA; Mac CPU/MPS is not this study")
        if bench.seed != expected.seed:
            raise ValueError("HY-11 declares exactly one seed per point")
        if float(bench.parameters.get("lambda_pix")) != expected.lambda_pix:
            raise ValueError("HY-11 lambda_pix drifted")
        if float(bench.parameters.get("lambda_sem")) != expected.lambda_sem:
            raise ValueError("HY-11 lambda_sem drifted")
        if set(bench.case_ids) != set(HY11_LASH_CASES):
            raise ValueError("HY-11 lash cells are portrait-01 and portrait-02")
        seeds.append(bench.seed or -1)
    if len(set(seeds)) != len(HY11_GRID):
        raise ValueError("HY-11 seeds must be unique; best-of-n is forbidden")
    if HY11_SEEDS_PER_POINT != 1:
        raise ValueError("HY-11 seeds-per-point must stay 1")


def hy11_protocol_gate() -> dict[str, object]:
    """Machine copy of the freeze: no inference, no Simple slider, no ranking."""

    return {
        "protocol": HY11_PROTOCOL,
        "registered_at": HY11_REGISTERED_AT,
        "scale": HY11_SCALE,
        "seeds_per_point": HY11_SEEDS_PER_POINT,
        "best_of_n": False,
        "simple_slider": False,
        "managed_cache": False,
        "inference_in_this_lot": False,
        "lash_roles": list(HY11_LASH_ROLES),
        "lash_cases": list(HY11_LASH_CASES),
        "text_roles": list(HY11_TEXT_ROLES),
        "grid": [point.model_dump() for point in HY11_GRID],
        "a7": a7_exception().model_dump(),
    }
