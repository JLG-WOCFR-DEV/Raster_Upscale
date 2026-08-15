from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

from raster_upscale.image.io import sha256_file
from raster_upscale.metrics.redgradation import compute_redgradation_metrics
from raster_upscale.metrics.registry import CalibrationStatus
from raster_upscale.metrics.seams import compute_seam_metrics
from raster_upscale.postprocess.schema import (
    DiagnosticAvailability,
    DiagnosticCategory,
    PostprocessDiagnosticRecord,
    PostprocessSignal,
)
from raster_upscale.runs.schema import RunRecord
from raster_upscale.storage import write_json_atomic

_OBSERVATION_ONLY = "Observation only; no product acceptance threshold is calibrated."
_TRANSPORT_FACT = "Transport fact; this does not predict perceptual quality."


def build_postprocess_diagnostics(
    *,
    run_directory: Path,
    record: RunRecord,
    input_path: Path,
    output_path: Path,
    vertical_boundaries: tuple[int, ...] = (),
    horizontal_boundaries: tuple[int, ...] = (),
) -> PostprocessDiagnosticRecord:
    """Build reference-free signals without deriving a verdict or aggregate score."""
    signals: list[PostprocessSignal] = []
    metric_values: dict[str, float] = {}
    warnings: list[str] = []
    artifacts: dict[str, str] = {}

    signals.extend(_geometry_signals(record))
    signals.extend(_transport_signals(record))
    signals.extend(_clipping_signals(input_path, output_path))

    try:
        redgradation = compute_redgradation_metrics(output_path, input_path)
        for metric_id, label, unit in (
            ("redgrad_input_mae_rgb", "Redgradation MAE", "code-value"),
            ("redgrad_input_ssim", "Redgradation SSIM", "score"),
            ("redgrad_input_mae_std", "Redgradation kernel spread", "code-value"),
        ):
            value = float(redgradation[metric_id])
            metric_values[metric_id] = value
            signals.append(
                PostprocessSignal(
                    signal_id=metric_id,
                    category=DiagnosticCategory.REDGRADATION,
                    label=label,
                    value=value,
                    unit=unit,
                    protocol="redgradation-cycle-v1",
                    calibration=CalibrationStatus.UNCALIBRATED,
                    availability=DiagnosticAvailability.OBSERVED,
                    evidence={
                        "primary_kernel": str(redgradation["redgrad_kernel_primary"]),
                        "kernel_count": len(redgradation["redgrad_kernels"]),
                    },
                    limitation=(
                        "Cycle consistency is not a calibrated hallucination or preference score."
                    ),
                )
            )
    except (OSError, ValueError) as exc:
        warnings.append(f"Redgradation diagnostics unavailable: {exc}")
        signals.append(
            _unavailable_signal(
                signal_id="redgradation_cycle",
                category=DiagnosticCategory.REDGRADATION,
                label="Redgradation cycle",
                unit="multiple",
                protocol="redgradation-cycle-v1",
                reason=str(exc),
            )
        )

    if vertical_boundaries or horizontal_boundaries:
        try:
            preview_path = run_directory / "artifacts" / "postprocess-seams.png"
            seam_metrics, preview = compute_seam_metrics(
                output_path,
                vertical_boundaries=vertical_boundaries,
                horizontal_boundaries=horizontal_boundaries,
                reference_path=None,
                source_path=input_path,
                preview_path=preview_path,
            )
            for metric_id, label, unit in (
                (
                    "seam_max_boundary_mean_excess_luma",
                    "Maximum seam mean excess",
                    "luma-code-value",
                ),
                (
                    "seam_max_boundary_p95_excess_luma",
                    "Maximum seam p95 excess",
                    "luma-code-value",
                ),
                (
                    "seam_max_suspicious_fraction",
                    "Maximum suspicious seam fraction",
                    "fraction",
                ),
            ):
                signals.append(
                    PostprocessSignal(
                        signal_id=f"source_{metric_id}",
                        category=DiagnosticCategory.SEAMS,
                        label=label,
                        value=float(seam_metrics[metric_id]),
                        unit=unit,
                        protocol="seam-bicubic-source-residual-v1",
                        calibration=CalibrationStatus.UNCALIBRATED,
                        availability=DiagnosticAvailability.OBSERVED,
                        evidence={
                            "comparison_mode": str(seam_metrics["seam_analysis_mode"]),
                            "boundary_count": int(seam_metrics["seam_boundary_count"]),
                        },
                        limitation=(
                            "Boundary excess is uncalibrated and can reflect real image structure."
                        ),
                    )
                )
            if preview is not None:
                artifacts["seam_preview"] = preview.relative_to(run_directory).as_posix()
        except (OSError, ValueError) as exc:
            warnings.append(f"Source-only seam diagnostics unavailable: {exc}")
            signals.append(
                _unavailable_signal(
                    signal_id="source_seam_analysis",
                    category=DiagnosticCategory.SEAMS,
                    label="Source-only seam analysis",
                    unit="multiple",
                    protocol="seam-bicubic-source-residual-v1",
                    reason=str(exc),
                )
            )
    else:
        signals.append(
            PostprocessSignal(
                signal_id="source_seam_analysis",
                category=DiagnosticCategory.SEAMS,
                label="Source-only seam analysis",
                unit="multiple",
                protocol="seam-bicubic-source-residual-v1",
                calibration=CalibrationStatus.UNCALIBRATED,
                availability=DiagnosticAvailability.NOT_APPLICABLE,
                evidence={"declared_boundary_count": 0},
                limitation="No tile boundary was declared; absence of a signal is not a pass.",
            )
        )

    diagnostics = PostprocessDiagnosticRecord(
        run_id=record.run_id,
        created_at=datetime.now(UTC),
        input_sha256=sha256_file(input_path),
        output_sha256=sha256_file(output_path),
        signals=signals,
        metric_values=metric_values,
        artifacts=artifacts,
        warnings=warnings,
    )
    destination = run_directory / "artifacts" / "postprocess.json"
    write_json_atomic(destination, diagnostics.model_dump(mode="json"))
    record.artifacts["postprocess_diagnostics"] = destination.relative_to(
        run_directory
    ).as_posix()
    record.adapter_metrics["postprocess_diagnostics_sha256"] = sha256_file(destination)
    for name, relative in diagnostics.artifacts.items():
        record.artifacts[f"postprocess_{name}"] = relative
    record.quality_metrics.update(metric_values)
    return diagnostics


def load_postprocess_diagnostics(
    run_directory: Path,
    record: RunRecord,
) -> PostprocessDiagnosticRecord | None:
    relative = record.artifacts.get("postprocess_diagnostics")
    if not relative:
        return None
    root = run_directory.resolve()
    candidate = root / relative
    current = root
    for part in Path(relative).parts:
        if part in {"", "."}:
            continue
        current = current / part
        if current.is_symlink():
            raise ValueError("postprocess diagnostics path must not contain a symlink")
    try:
        path = candidate.resolve(strict=True)
        path.relative_to(root)
    except (FileNotFoundError, ValueError) as exc:
        raise ValueError("postprocess diagnostics path escapes or is missing") from exc
    if path.is_symlink() or not path.is_file():
        raise ValueError("postprocess diagnostics must be a regular file")
    expected = record.adapter_metrics.get("postprocess_diagnostics_sha256")
    if isinstance(expected, str) and sha256_file(path) != expected:
        raise ValueError("postprocess diagnostics SHA-256 differs from run.json")
    return PostprocessDiagnosticRecord.model_validate_json(path.read_text(encoding="utf-8"))


def _geometry_signals(record: RunRecord) -> list[PostprocessSignal]:
    if record.geometry is None or record.output is None:
        return [
            _unavailable_signal(
                signal_id="geometry_dimensions",
                category=DiagnosticCategory.GEOMETRY,
                label="Output geometry",
                unit="pixels",
                protocol="exact-target-geometry-v1",
                reason="run geometry or output metadata is missing",
                calibration=CalibrationStatus.DESCRIPTIVE,
            )
        ]
    expected_width = record.geometry.target_width
    expected_height = record.geometry.target_height
    actual_width = int(record.output["width"])
    actual_height = int(record.output["height"])
    return [
        PostprocessSignal(
            signal_id="geometry_dimensions",
            category=DiagnosticCategory.GEOMETRY,
            label="Output geometry",
            value=f"{actual_width}×{actual_height}",
            unit="pixels",
            protocol="exact-target-geometry-v1",
            calibration=CalibrationStatus.DESCRIPTIVE,
            availability=DiagnosticAvailability.OBSERVED,
            evidence={
                "expected_width": expected_width,
                "expected_height": expected_height,
                "actual_width": actual_width,
                "actual_height": actual_height,
                "width_delta": actual_width - expected_width,
                "height_delta": actual_height - expected_height,
            },
            limitation=_TRANSPORT_FACT,
        )
    ]


def _transport_signals(record: RunRecord) -> list[PostprocessSignal]:
    input_meta = record.input.get("normalized") if record.input else None
    output_meta = record.output
    if not isinstance(input_meta, dict) or not isinstance(output_meta, dict):
        reason = "normalized input or output metadata is missing"
        return [
            _unavailable_signal(
                signal_id="alpha_preservation",
                category=DiagnosticCategory.ALPHA,
                label="Alpha channel preservation",
                unit="boolean",
                protocol="image-transport-v1",
                reason=reason,
                calibration=CalibrationStatus.DESCRIPTIVE,
            ),
            _unavailable_signal(
                signal_id="icc_preservation",
                category=DiagnosticCategory.ICC,
                label="ICC profile preservation",
                unit="boolean",
                protocol="image-transport-v1",
                reason=reason,
                calibration=CalibrationStatus.DESCRIPTIVE,
            ),
        ]
    input_alpha = bool(input_meta.get("has_alpha"))
    output_alpha = bool(output_meta.get("has_alpha"))
    alpha = PostprocessSignal(
        signal_id="alpha_preservation",
        category=DiagnosticCategory.ALPHA,
        label="Alpha channel preservation",
        value=output_alpha if input_alpha else None,
        unit="boolean",
        protocol="image-transport-v1",
        calibration=CalibrationStatus.DESCRIPTIVE,
        availability=(
            DiagnosticAvailability.OBSERVED
            if input_alpha
            else DiagnosticAvailability.NOT_APPLICABLE
        ),
        evidence={"input_has_alpha": input_alpha, "output_has_alpha": output_alpha},
        limitation=_TRANSPORT_FACT,
    )
    input_icc = input_meta.get("icc_profile_sha256")
    output_icc = output_meta.get("icc_profile_sha256")
    icc = PostprocessSignal(
        signal_id="icc_preservation",
        category=DiagnosticCategory.ICC,
        label="ICC profile preservation",
        value=(input_icc == output_icc) if input_icc else None,
        unit="boolean",
        protocol="image-transport-v1",
        calibration=CalibrationStatus.DESCRIPTIVE,
        availability=(
            DiagnosticAvailability.OBSERVED
            if input_icc
            else DiagnosticAvailability.NOT_APPLICABLE
        ),
        evidence={
            "input_icc_sha256": str(input_icc) if input_icc else None,
            "output_icc_sha256": str(output_icc) if output_icc else None,
        },
        limitation=_TRANSPORT_FACT,
    )
    return [alpha, icc]


def _clipping_signals(input_path: Path, output_path: Path) -> list[PostprocessSignal]:
    input_clip = _clipping_fractions(input_path)
    output_clip = _clipping_fractions(output_path)
    values = (
        (
            "clipping_low_fraction",
            "Output code-value floor fraction",
            output_clip["low"],
        ),
        (
            "clipping_high_fraction",
            "Output code-value ceiling fraction",
            output_clip["high"],
        ),
        (
            "clipping_total_delta_from_input",
            "Clipping fraction delta from input",
            output_clip["total"] - input_clip["total"],
        ),
    )
    return [
        PostprocessSignal(
            signal_id=signal_id,
            category=DiagnosticCategory.CLIPPING,
            label=label,
            value=round(float(value), 8),
            unit="fraction",
            protocol="encoded-rgb-clipping-reference-free-v1",
            calibration=CalibrationStatus.UNCALIBRATED,
            availability=DiagnosticAvailability.OBSERVED,
            evidence={
                "input_total_fraction": round(input_clip["total"], 8),
                "output_total_fraction": round(output_clip["total"], 8),
            },
            limitation=(
                "Encoded-RGB extrema can be intentional and are not a scene-linear clipping verdict."
            ),
        )
        for signal_id, label, value in values
    ]


def _clipping_fractions(path: Path) -> dict[str, float]:
    with Image.open(path) as raw:
        rgb = np.asarray(ImageOps.exif_transpose(raw).convert("RGB"), dtype=np.uint8)
    low = float(np.mean(rgb == 0))
    high = float(np.mean(rgb == 255))
    return {"low": low, "high": high, "total": low + high}


def _unavailable_signal(
    *,
    signal_id: str,
    category: DiagnosticCategory,
    label: str,
    unit: str,
    protocol: str,
    reason: str,
    calibration: CalibrationStatus = CalibrationStatus.UNCALIBRATED,
) -> PostprocessSignal:
    return PostprocessSignal(
        signal_id=signal_id,
        category=category,
        label=label,
        unit=unit,
        protocol=protocol,
        calibration=calibration,
        availability=DiagnosticAvailability.UNAVAILABLE,
        evidence={"reason": reason},
        limitation=_OBSERVATION_ONLY,
    )
