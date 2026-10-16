"""HY-25 / SeedVR2 ×2→×2 vs ×4: freeze before inference; never a product 16×."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from raster_upscale.campaign.schema import CampaignManifest

HY25_PROTOCOL = "hy25-seedvr2-2x2-vs-4x-v1"
HY25_REGISTERED_AT = "2026-09-16"
HY25_CAMPAIGN_ID = "hy25-seedvr2-2x2-vs-4x-v1"
HY25_MODEL = "mflux-seedvr2-3b"
HY25_DEVICE = "mlx"
HY25_DTYPE = "fp16"
HY25_SEEDS_PER_CELL = 1
HY25_LASH_ROLES = ("lashes",)
HY25_LASH_CASES = ("portrait-01", "portrait-02")
HY25_TEXT_ROLES = ("glyph-s6", "word-funsd")
HY25_ALLOWED_ISSUES = (
    "sans-ecart-utile",
    "x2-then-x2-worse",
    "a-revoir-avec-humain",
)
HY25_FROZEN_PARAMETERS = {
    "softness": 0.0,
    "quantize_bits": 8,
    "mlx_cache_limit_gb": 0,
}


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Hy25Arm(StrictModel):
    id: str = Field(pattern=r"^seedvr2-x[0-9].+")
    protocol_arm: Literal["x4-direct", "x2-then-x2"]
    protocol_scale: Literal[2, 4]
    execute_via: Literal["campaign-run-honest", "two-session-reinject"]
    seed: int
    chain_stages: tuple[int, ...] | None = None


HY25_ARMS: tuple[Hy25Arm, ...] = (
    Hy25Arm(
        id="seedvr2-x4-direct",
        protocol_arm="x4-direct",
        protocol_scale=4,
        execute_via="campaign-run-honest",
        seed=2026091605,
    ),
    Hy25Arm(
        id="seedvr2-x2-then-x2",
        protocol_arm="x2-then-x2",
        protocol_scale=2,
        execute_via="two-session-reinject",
        seed=2026091606,
        chain_stages=(2, 2),
    ),
)


class Hy25Cell(StrictModel):
    role_id: str
    arm_id: str
    observed: bool
    judges_missing: list[str] = Field(default_factory=list)


class Hy25HostSnapshot(StrictModel):
    observed_at: str
    os: str
    machine: str
    mlx_available: bool
    cuda_host_mixed_in: bool
    seedvr2_asset: Literal["verified", "missing", "unpinned"]
    campaign_run_used_for_chain: bool
    simple_slider_added: bool
    best_of_n: bool
    useful_gap: bool | None = None
    chain_worse_than_direct: bool | None = None
    cells: list[Hy25Cell]


class Hy25Decision(StrictModel):
    schema_version: Literal[1] = 1
    document_type: Literal["hy25-seedvr2-2x2-vs-4x"] = "hy25-seedvr2-2x2-vs-4x"
    registered_at: str = HY25_REGISTERED_AT
    protocol: str = HY25_PROTOCOL
    model_id: Literal["mflux-seedvr2-3b"] = HY25_MODEL
    outcome: Literal[
        "preuves-insuffisantes",
        "sans-ecart-utile",
        "x2-then-x2-worse",
        "a-revoir-avec-humain",
    ]
    product_admission: Literal[False] = False
    simple_slider: Literal[False] = False
    ranking_published: Literal[False] = False
    missing_cells: list[str]
    issues: list[Literal["sans-ecart-utile", "x2-then-x2-worse", "a-revoir-avec-humain"]]
    reasons: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_honesty(self) -> Hy25Decision:
        if self.product_admission:
            raise ValueError("HY-25 cannot admit a product scale")
        if self.simple_slider:
            raise ValueError("HY-25 must not add a Simple 8×/16× slider")
        if self.ranking_published:
            raise ValueError("HY-25 must not publish a ranking")
        if "admis-pour-produit" in self.issues:
            raise ValueError("admis pour produit is not a possible HY-25 issue")
        if self.outcome == "preuves-insuffisantes" and self.issues:
            raise ValueError("unobserved HY-25 cannot close a measured issue")
        if self.outcome != "preuves-insuffisantes" and self.outcome not in self.issues:
            raise ValueError("measured HY-25 outcome must be listed as an issue")
        return self


def unobserved_hy25_cells() -> list[Hy25Cell]:
    return [
        Hy25Cell(role_id=role, arm_id=arm.id, observed=False)
        for role in (*HY25_LASH_ROLES, *HY25_TEXT_ROLES)
        for arm in HY25_ARMS
    ]


def _chain_stages(value: object) -> tuple[int, ...] | None:
    if value is None:
        return None
    if not isinstance(value, (list, tuple)):
        raise ValueError("HY-25 chain_stages must be a list of integers")
    return tuple(int(item) for item in value)


def assert_hy25_campaign(campaign: CampaignManifest) -> None:
    if campaign.id != HY25_CAMPAIGN_ID:
        raise ValueError(f"HY-25 campaign id drifted: {campaign.id}")
    if "scoreboard" in campaign.judges:
        raise ValueError("HY-25 must not average a scoreboard")
    if len(campaign.benchmarks) != len(HY25_ARMS):
        raise ValueError("HY-25 is two declared arms, not a scale sweep")
    seeds: list[int] = []
    for bench, expected in zip(campaign.benchmarks, HY25_ARMS, strict=True):
        if bench.id != expected.id:
            raise ValueError(f"HY-25 arm id drifted: {bench.id}")
        if bench.model != HY25_MODEL:
            raise ValueError("HY-25 does not add a popular engine")
        if bench.device != HY25_DEVICE:
            raise ValueError("HY-25 host is Mac MLX; CUDA/CPU is not this study")
        if bench.dtype != HY25_DTYPE:
            raise ValueError("HY-25 dtype is fp16 q8, matching R4 SeedVR2")
        if bench.seed != expected.seed:
            raise ValueError("HY-25 declares exactly one seed per cell")
        if float(bench.parameters.get("softness")) != HY25_FROZEN_PARAMETERS["softness"]:
            raise ValueError("HY-25 softness drifted")
        if int(bench.parameters.get("quantize_bits")) != HY25_FROZEN_PARAMETERS["quantize_bits"]:
            raise ValueError("HY-25 quantize_bits drifted")
        cache_limit = int(bench.parameters.get("mlx_cache_limit_gb"))
        if cache_limit != HY25_FROZEN_PARAMETERS["mlx_cache_limit_gb"]:
            raise ValueError("HY-25 mlx_cache_limit_gb drifted")
        if bench.parameters.get("protocol_arm") != expected.protocol_arm:
            raise ValueError("HY-25 protocol_arm drifted")
        if int(bench.parameters.get("protocol_scale")) != expected.protocol_scale:
            raise ValueError("HY-25 protocol_scale drifted")
        if bench.parameters.get("execute_via") != expected.execute_via:
            raise ValueError("HY-25 execute_via drifted")
        if _chain_stages(bench.parameters.get("chain_stages")) != expected.chain_stages:
            raise ValueError("HY-25 chain_stages drifted")
        if expected.chain_stages is not None and sum(expected.chain_stages) != 4:
            raise ValueError("HY-25 chained geometry is ×2 then ×2, not 8×/16×")
        if set(bench.case_ids) != set(HY25_LASH_CASES):
            raise ValueError("HY-25 lash cells are portrait-01 and portrait-02")
        seeds.append(bench.seed or -1)
    if len(set(seeds)) != len(HY25_ARMS):
        raise ValueError("HY-25 seeds must be unique; best-of-n is forbidden")
    if HY25_SEEDS_PER_CELL != 1:
        raise ValueError("HY-25 seeds-per-cell must stay 1")


def hy25_protocol_gate() -> dict[str, object]:
    """Machine copy of the freeze: no inference, no Simple 16×, no product admission."""

    return {
        "protocol": HY25_PROTOCOL,
        "registered_at": HY25_REGISTERED_AT,
        "model": HY25_MODEL,
        "device": HY25_DEVICE,
        "dtype": HY25_DTYPE,
        "seeds_per_cell": HY25_SEEDS_PER_CELL,
        "best_of_n": False,
        "simple_slider": False,
        "product_admission": False,
        "inference_in_this_lot": False,
        "mac_duration_is_not_cuda": True,
        "lash_roles": list(HY25_LASH_ROLES),
        "lash_cases": list(HY25_LASH_CASES),
        "text_roles": list(HY25_TEXT_ROLES),
        "allowed_issues": list(HY25_ALLOWED_ISSUES),
        "forbidden_issue": "admis-pour-produit",
        "arms": [arm.model_dump() for arm in HY25_ARMS],
        "parameters": dict(HY25_FROZEN_PARAMETERS),
    }


def decide_hy25_chain(snapshot: Hy25HostSnapshot) -> Hy25Decision:
    if snapshot.best_of_n:
        raise ValueError("HY-25 forbids best-of-n")
    if snapshot.simple_slider_added:
        raise ValueError("HY-25 must not add a Simple 8×/16× slider")

    required = {
        (role, arm.id) for role in (*HY25_LASH_ROLES, *HY25_TEXT_ROLES) for arm in HY25_ARMS
    }
    present = {(cell.role_id, cell.arm_id) for cell in snapshot.cells}
    missing = [
        f"{cell.role_id}/{cell.arm_id}"
        for cell in snapshot.cells
        if not cell.observed or cell.judges_missing
    ]
    for role_id, arm_id in sorted(required - present):
        missing.append(f"{role_id}/{arm_id}")

    reasons: list[str] = []
    if snapshot.cuda_host_mixed_in:
        reasons.append("Mac MLX wall-clock was mixed with CUDA; this is not that study.")
    if not snapshot.mlx_available:
        reasons.append("MLX is unavailable; SeedVR2 3B q8 was not run on this Mac host.")
    if snapshot.seedvr2_asset != "verified":
        reasons.append("SeedVR2 3B q8 assets are missing or unpinned; HY-25 does not fetch.")
    if snapshot.campaign_run_used_for_chain:
        reasons.append(
            "The ×2→×2 arm was executed via campaign run; that would target the 4× "
            "reference in one pass."
        )
    if missing:
        reasons.append(
            "HY-09 lashes, glyph-s6, and word-funsd cells are not observed on both arms."
        )

    comparison_valid = (
        not missing
        and snapshot.mlx_available
        and snapshot.seedvr2_asset == "verified"
        and not snapshot.cuda_host_mixed_in
        and not snapshot.campaign_run_used_for_chain
    )
    issues: list[Literal["sans-ecart-utile", "x2-then-x2-worse", "a-revoir-avec-humain"]] = []
    if not comparison_valid:
        outcome: Literal[
            "preuves-insuffisantes",
            "sans-ecart-utile",
            "x2-then-x2-worse",
            "a-revoir-avec-humain",
        ] = "preuves-insuffisantes"
        if not reasons:
            reasons.append("HY-25 sessions were not executed in this lot.")
    elif snapshot.chain_worse_than_direct:
        outcome = "x2-then-x2-worse"
        issues = ["x2-then-x2-worse"]
        reasons.append("Chained ×2 then ×2 is worse than a single ×4 on a declared cell.")
    elif snapshot.useful_gap is False:
        outcome = "sans-ecart-utile"
        issues = ["sans-ecart-utile"]
        reasons.append("No useful gap between chained ×2 and direct ×4 on lashes or text.")
    else:
        outcome = "a-revoir-avec-humain"
        issues = ["a-revoir-avec-humain"]
        reasons.append(
            "A gap exists or is unrated; a named human fidelity review is required. "
            "admis pour produit is not a possible HY-25 issue."
        )

    return Hy25Decision(
        outcome=outcome,
        missing_cells=sorted(set(missing)),
        issues=issues,
        reasons=reasons,
    )
