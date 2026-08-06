from pathlib import Path

import numpy as np
from PIL import Image

from raster_upscale.metrics.seams import compute_seam_metrics


def _gradient(width: int, height: int) -> np.ndarray:
    x = np.linspace(0, 255, width, dtype=np.float32)
    y = np.linspace(0, 40, height, dtype=np.float32)[:, None]
    plane = np.clip(x[None, :] + y, 0, 255)
    return np.stack([plane, plane, plane], axis=2).astype(np.uint8)


def test_reference_residual_ignores_legitimate_edge_at_boundary(tmp_path: Path) -> None:
    reference = _gradient(96, 64)
    reference[:, 48:, :] = np.clip(reference[:, 48:, :] + 35, 0, 255)
    output_path = tmp_path / "output.png"
    reference_path = tmp_path / "reference.png"
    Image.fromarray(reference, mode="RGB").save(output_path)
    Image.fromarray(reference, mode="RGB").save(reference_path)

    metrics, preview = compute_seam_metrics(
        output_path,
        vertical_boundaries=[48],
        reference_path=reference_path,
        preview_path=tmp_path / "seams.png",
    )

    assert metrics["seam_analysis_mode"] == "reference-residual"
    assert metrics["seam_max_boundary_mean_excess_luma"] == 0
    assert metrics["seam_max_suspicious_fraction"] == 0
    assert preview is not None and preview.is_file()


def test_reference_residual_detects_tile_brightness_step(tmp_path: Path) -> None:
    reference = _gradient(96, 64)
    output = reference.astype(np.int16)
    output[:, 48:, :] += 18
    output = np.clip(output, 0, 255).astype(np.uint8)
    output_path = tmp_path / "output.png"
    reference_path = tmp_path / "reference.png"
    Image.fromarray(output, mode="RGB").save(output_path)
    Image.fromarray(reference, mode="RGB").save(reference_path)

    metrics, _ = compute_seam_metrics(
        output_path,
        vertical_boundaries=[48],
        reference_path=reference_path,
    )

    assert metrics["seam_max_boundary_mean_excess_luma"] > 10
    assert metrics["seam_max_suspicious_fraction"] > 0.8
    assert metrics["seam_boundaries"][0]["signed_coherence"] > 0.9


def test_source_residual_supports_horizontal_boundaries(tmp_path: Path) -> None:
    source = Image.fromarray(_gradient(48, 32), mode="RGB")
    output = source.resize((96, 64), Image.Resampling.BICUBIC)
    array = np.asarray(output, dtype=np.int16).copy()
    array[32:, :, :] += 12
    output_path = tmp_path / "output.png"
    source_path = tmp_path / "source.png"
    Image.fromarray(np.clip(array, 0, 255).astype(np.uint8), mode="RGB").save(output_path)
    source.save(source_path)

    metrics, _ = compute_seam_metrics(
        output_path,
        horizontal_boundaries=[32],
        source_path=source_path,
    )

    assert metrics["seam_analysis_mode"] == "bicubic-source-residual"
    assert metrics["seam_horizontal_boundary_count"] == 1
    assert metrics["seam_max_boundary_mean_excess_luma"] > 5
