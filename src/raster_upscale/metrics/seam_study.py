from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from raster_upscale.metrics.seam_charts import (
    PROTOCOL_ID,
    SeamChart,
    write_seam_charts,
)
from raster_upscale.metrics.seams import compute_seam_metrics
from raster_upscale.storage import write_json_atomic

INSTRUMENT_COMPARISON_WINDOW = 6
INSTRUMENT_ABSOLUTE_THRESHOLD = 3.0
INSTRUMENT_RATIO_THRESHOLD = 1.5


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SeamInstrumentRecord(StrictModel):
    comparison_window: Literal[6] = INSTRUMENT_COMPARISON_WINDOW
    absolute_threshold: Literal[3.0] = INSTRUMENT_ABSOLUTE_THRESHOLD
    ratio_threshold: Literal[1.5] = INSTRUMENT_RATIO_THRESHOLD
    residual_mode: Literal["reference-residual"] = "reference-residual"


class SeamCaseObservation(StrictModel):
    case_id: str = Field(min_length=1)
    split: Literal["calibration", "holdout"]
    kind: Literal["absent", "injected", "crossing-edge"]
    amplitude: int = Field(ge=0)
    offset: int
    declared_boundary: int = Field(ge=0)
    output_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    reference_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    metrics_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    replay_metrics_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    bit_exact_replay: bool
    mean_excess: float
    p95_excess: float
    suspicious_fraction: float
    vertical_boundaries: list[int] = Field(default_factory=list)
    horizontal_boundaries: list[int] = Field(default_factory=list)


class SeamCalibrationStudy(StrictModel):
    schema_version: Literal[1] = 1
    document_type: Literal["seam-calibration-study"] = "seam-calibration-study"
    created_at: datetime
    protocol: Literal["seam-calibration-v1"] = PROTOCOL_ID
    calibration: Literal["uncalibrated"] = "uncalibrated"
    qualification_status: Literal["exploratory"] = "exploratory"
    decision_status: Literal["not-a-gate"] = "not-a-gate"
    holdout_used_for_threshold: Literal[False] = False
    selected_threshold: None = None
    deterministic_claim: Literal["not-claimed"] = "not-claimed"
    instrument: SeamInstrumentRecord = Field(default_factory=SeamInstrumentRecord)
    cases: list[SeamCaseObservation] = Field(min_length=1)
    calibration_case_ids: list[str] = Field(min_length=1)
    holdout_case_ids: list[str] = Field(min_length=1)
    calibration_injected_mean_excess_by_amplitude: dict[str, float] = Field(
        default_factory=dict
    )
    limitations: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_study(self) -> SeamCalibrationStudy:
        if self.created_at.utcoffset() is None:
            raise ValueError("seam calibration created_at must be timezone-aware")
        observed = {item.case_id: item for item in self.cases}
        if list(observed) != [item.case_id for item in self.cases]:
            raise ValueError("seam calibration case ids must be unique")
        if set(self.calibration_case_ids) | set(self.holdout_case_ids) != set(observed):
            raise ValueError("calibration/holdout ids must cover the observed cases")
        if set(self.calibration_case_ids) & set(self.holdout_case_ids):
            raise ValueError("a case cannot be both calibration and holdout")
        for item in self.cases:
            if item.split == "calibration" and item.case_id not in self.calibration_case_ids:
                raise ValueError(f"{item.case_id} is calibration but missing from the split list")
            if item.split == "holdout" and item.case_id not in self.holdout_case_ids:
                raise ValueError(f"{item.case_id} is holdout but missing from the split list")
        return self


def run_seam_calibration_study(directory: Path) -> SeamCalibrationStudy:
    """Measure known injected seams. Never selects a product threshold."""
    charts = write_seam_charts(directory / "charts")
    observations = [_observe_chart(chart) for chart in charts]
    calibration = [item for item in observations if item.split == "calibration"]
    holdout = [item for item in observations if item.split == "holdout"]
    response = {
        f"{item.amplitude}": item.mean_excess
        for item in calibration
        if item.kind == "injected" and item.offset == 0 and item.case_id.startswith("cal-injected-a")
    }
    study = SeamCalibrationStudy(
        created_at=datetime.now(UTC),
        cases=observations,
        calibration_case_ids=[item.case_id for item in calibration],
        holdout_case_ids=[item.case_id for item in holdout],
        calibration_injected_mean_excess_by_amplitude=response,
        limitations=[
            "Instrument response on synthetic steps, not a perceptual seam score.",
            "Holdout cases are recorded and must stay unused for threshold selection.",
            "Bit-exact replay applies only to the detector on identical PNG bytes.",
            "No tiled-engine determinism claim and no pass/fail badge.",
        ],
    )
    write_json_atomic(directory / "seam-calibration-study.json", study.model_dump(mode="json"))
    return study


def _observe_chart(chart: SeamChart) -> SeamCaseObservation:
    first = _measure(chart)
    replay = _measure(chart)
    first_hash = _metrics_sha256(first)
    replay_hash = _metrics_sha256(replay)
    return SeamCaseObservation(
        case_id=chart.spec.case_id,
        split=chart.spec.split,
        kind=chart.spec.kind,
        amplitude=chart.spec.amplitude,
        offset=chart.spec.offset,
        declared_boundary=chart.spec.declared_boundary,
        output_sha256=chart.output_sha256,
        reference_sha256=chart.reference_sha256,
        metrics_sha256=first_hash,
        replay_metrics_sha256=replay_hash,
        bit_exact_replay=first_hash == replay_hash,
        mean_excess=float(first.get("seam_max_boundary_mean_excess_luma") or 0.0),
        p95_excess=float(first.get("seam_max_boundary_p95_excess_luma") or 0.0),
        suspicious_fraction=float(first.get("seam_max_suspicious_fraction") or 0.0),
        vertical_boundaries=list(chart.vertical_boundaries),
        horizontal_boundaries=list(chart.horizontal_boundaries),
    )


def _measure(chart: SeamChart) -> dict[str, Any]:
    metrics, _ = compute_seam_metrics(
        chart.output_path,
        vertical_boundaries=chart.vertical_boundaries,
        horizontal_boundaries=chart.horizontal_boundaries,
        reference_path=chart.reference_path,
        comparison_window=INSTRUMENT_COMPARISON_WINDOW,
        absolute_threshold=INSTRUMENT_ABSOLUTE_THRESHOLD,
        ratio_threshold=INSTRUMENT_RATIO_THRESHOLD,
    )
    return metrics


def observe_external_seams(
    *,
    output_path: Path,
    reference_path: Path | None,
    vertical_boundaries: list[int] | tuple[int, ...],
    horizontal_boundaries: list[int] | tuple[int, ...] = (),
    source_label: str,
) -> dict[str, Any]:
    """Record detector output on an external image. Never a calibration source."""
    metrics, _ = compute_seam_metrics(
        output_path,
        vertical_boundaries=vertical_boundaries,
        horizontal_boundaries=horizontal_boundaries,
        reference_path=reference_path,
        comparison_window=INSTRUMENT_COMPARISON_WINDOW,
        absolute_threshold=INSTRUMENT_ABSOLUTE_THRESHOLD,
        ratio_threshold=INSTRUMENT_RATIO_THRESHOLD,
    )
    return {
        "protocol": PROTOCOL_ID,
        "role": "external-observation",
        "used_for_threshold": False,
        "source_label": source_label,
        "output_path": output_path.as_posix(),
        "metrics": metrics,
        "metrics_sha256": _metrics_sha256(metrics),
    }


def _metrics_sha256(metrics: dict[str, Any]) -> str:
    encoded = json.dumps(
        metrics,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
