"""A05 / HY-10 conservative CNN admission: never a look-better mean."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from raster_upscale.corpus.hybrid_rois import REQUIRED_ROLE_IDS, load_hybrid_roi_catalog

A05_CANDIDATES = (
    "realplksr-nomos-webphoto-4x",
    "realesrgan-x4plus-control",
)
A05_ANCHOR = "lanczos"
A05_PROTOCOL = "a05-conservative-admission-v1"
A05_REGISTERED_AT = "2026-09-16"


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class A05Cell(StrictModel):
    role_id: str
    scale: Literal[2, 4]
    observed: bool
    judges_missing: list[str] = Field(default_factory=list)


class A05HostSnapshot(StrictModel):
    observed_at: str
    os: str
    machine: str
    cuda_available: bool
    mps_available: bool
    realplksr_asset: Literal["verified", "missing", "unpinned"]
    realesrgan_asset: Literal["verified", "missing", "unpinned"]
    paddleocr_ready: bool
    performance_envelope_measured: bool
    r4_numbers_reused: Literal[False] = False
    document_worse_than_lanczos: bool | None = None
    cells: list[A05Cell]


class A05ConservativeDecision(StrictModel):
    schema_version: Literal[1] = 1
    document_type: Literal["a05-conservative-admission"] = "a05-conservative-admission"
    registered_at: str = A05_REGISTERED_AT
    protocol: str = A05_PROTOCOL
    candidate_ids: tuple[str, ...] = A05_CANDIDATES
    anchor: str = A05_ANCHOR
    outcome: Literal["admis", "rejete", "preuves-insuffisantes"]
    texte_admitted: Literal[False] = False
    ranking_published: Literal[False] = False
    r4_numbers_reused: Literal[False] = False
    automatic_admission: Literal[False] = False
    missing_cells: list[str]
    reasons: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_honesty(self) -> A05ConservativeDecision:
        if self.texte_admitted:
            raise ValueError("A05 must not admit Texte")
        if self.ranking_published:
            raise ValueError("A05 must not publish a ranking")
        if self.r4_numbers_reused:
            raise ValueError("A05 must not requalify R4 numbers")
        if self.automatic_admission:
            raise ValueError("A05 never auto-admits a CNN")
        if self.outcome == "admis" and self.missing_cells:
            raise ValueError("cannot admit with missing hybrid ROI cells")
        return self


def unobserved_hybrid_cells(*, ocr_ready: bool) -> list[A05Cell]:
    catalog = load_hybrid_roi_catalog()
    cells: list[A05Cell] = []
    for role in catalog.roles:
        missing: list[str] = []
        if role.id in {"word-funsd", "word-xfund"} and not ocr_ready:
            missing = list(role.judges)
        for scale in (2, 4):
            cells.append(
                A05Cell(
                    role_id=role.id,
                    scale=scale,
                    observed=False,
                    judges_missing=missing,
                )
            )
    return cells


def decide_conservative_admission(snapshot: A05HostSnapshot) -> A05ConservativeDecision:
    if snapshot.r4_numbers_reused:
        raise ValueError("A05 must not requalify R4 numbers")
    reasons: list[str] = []
    missing = [
        f"{cell.role_id}×{cell.scale}"
        for cell in snapshot.cells
        if not cell.observed or cell.judges_missing
    ]
    observed_roles = {
        cell.role_id
        for cell in snapshot.cells
        if cell.observed and not cell.judges_missing
    }
    if not snapshot.cuda_available:
        reasons.append(
            "CUDA is unavailable; A05 performance (cold/warm, RAM, tiling) is not a Mac CPU result."
        )
    if not snapshot.mps_available and not snapshot.cuda_available:
        reasons.append("No MPS either; Real-PLKSR quality on this host is not an A05 envelope.")
    if snapshot.realesrgan_asset != "verified":
        reasons.append(
            "Real-ESRGAN x4plus control assets are missing or licence-unresolved; the control cell was not run."
        )
    if not snapshot.paddleocr_ready:
        reasons.append(
            "PaddleOCR is not ready; FUNSD EN and XFUND FR word cells cannot be judged at ×2 and ×4."
        )
    if not snapshot.performance_envelope_measured:
        reasons.append("Warm-start p50 / tiling / RSS envelope was not measured under this protocol.")
    if set(REQUIRED_ROLE_IDS) - observed_roles:
        reasons.append(
            "HY-09 hybrid ROI cells are not observed on candidate sessions (lashes, S6, real words, logo)."
        )
    if snapshot.document_worse_than_lanczos:
        reasons.append(
            "Document cells lose to Lanczos: Texte cannot be admitted from a photo look-better mean."
        )

    if not reasons:
        reasons.append("No A05 admission path remains after hybrid ROI and control gates.")

    complete = (
        not missing
        and snapshot.performance_envelope_measured
        and snapshot.realesrgan_asset == "verified"
        and snapshot.paddleocr_ready
        and (snapshot.cuda_available or snapshot.mps_available)
    )
    if complete and snapshot.document_worse_than_lanczos:
        outcome: Literal["admis", "rejete", "preuves-insuffisantes"] = "rejete"
    elif complete and snapshot.document_worse_than_lanczos is False:
        # Quality cells exist, but A05 still forbids automatic product admission.
        outcome = "preuves-insuffisantes"
        reasons.append(
            "Quality cells are complete but A05 still requires a named human fidelity review; no automatic admis."
        )
    else:
        outcome = "preuves-insuffisantes"

    return A05ConservativeDecision(
        outcome=outcome,
        missing_cells=missing,
        reasons=reasons,
    )
