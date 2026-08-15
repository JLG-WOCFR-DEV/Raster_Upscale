"""Build a controlled scale × JPEG degradation matrix corpus from base references.

Sources are typically smoke-corpus references (text + portrait). Each base image is
downsampled by one or more factors and run through one or more JPEG qualities.
"""

from __future__ import annotations

import shutil
from datetime import UTC, datetime
from pathlib import Path

from PIL import Image

from raster_upscale import __version__
from raster_upscale.corpus.degradations import apply_degradation
from raster_upscale.corpus.report import build_corpus_report
from raster_upscale.corpus.repository import load_corpus, save_corpus
from raster_upscale.corpus.schema import (
    CorpusCase,
    CorpusManifest,
    DegradationStep,
    RegionOfInterest,
)
from raster_upscale.image.io import inspect_image, sha256_file

DEFAULT_SOURCE_CASES = (
    "text-ui-document-01",
    "text-ui-document-02",
    "text-ui-document-03",
    "text-ui-document-04",
    "portrait-01",
    "portrait-02",
)
DEFAULT_SCALES = (2, 4)
DEFAULT_JPEG_QUALITIES = (30, 50, 70)


def generate_degradation_matrix_corpus(
    output_directory: Path,
    *,
    source_corpus: Path,
    source_case_ids: tuple[str, ...] = DEFAULT_SOURCE_CASES,
    scales: tuple[int, ...] = DEFAULT_SCALES,
    jpeg_qualities: tuple[int, ...] = DEFAULT_JPEG_QUALITIES,
    seed: int = 20260804,
    overwrite: bool = False,
    corpus_id: str = "degradation-matrix-v1",
) -> tuple[CorpusManifest, Path]:
    """Create a cartesian scale × JPEG matrix corpus under ``output_directory``."""
    if not scales or any(s < 2 for s in scales):
        raise ValueError("scales must be integers >= 2")
    if not jpeg_qualities or any(q < 1 or q > 100 for q in jpeg_qualities):
        raise ValueError("jpeg_qualities must be in 1..100")

    source_path = source_corpus.resolve()
    source = load_corpus(source_path)
    by_id = {case.id: case for case in source.cases}
    missing = [cid for cid in source_case_ids if cid not in by_id]
    if missing:
        raise ValueError(f"Source cases not found in {source_path}: {missing}")

    output_directory = output_directory.resolve()
    if output_directory.exists() and any(output_directory.iterdir()):
        if not overwrite:
            raise FileExistsError(
                f"Corpus directory is not empty: {output_directory}; use --overwrite"
            )
        shutil.rmtree(output_directory)
    output_directory.mkdir(parents=True, exist_ok=True)

    cases: list[CorpusCase] = []
    families: set[str] = set()
    case_index = 0
    for source_id in source_case_ids:
        base = by_id[source_id]
        ref_path = base.resolve_reference(source_path)
        with Image.open(ref_path) as image:
            reference = image.convert("RGB")
            reference.load()
        for scale in scales:
            for quality in jpeg_qualities:
                case_seed = seed + case_index * 97
                case_index += 1
                steps = [
                    DegradationStep(
                        operation="downsample",
                        parameters={"factor": int(scale), "resample": "lanczos"},
                    ),
                    DegradationStep(
                        operation="jpeg_roundtrip",
                        parameters={"quality": int(quality), "subsampling": 2},
                    ),
                ]
                degraded = apply_degradation(reference, steps, seed=case_seed)
                case_id = f"{source_id}-s{scale}-j{quality}"
                family = f"deg-{base.family}"
                families.add(family)
                cases.append(
                    _save_case(
                        output_directory,
                        case_id=case_id,
                        family=family,
                        title=f"{base.title} · ×{scale} · JPEG{quality}",
                        description=(
                            f"Degradation matrix from {source_id}: "
                            f"lanczos downsample ×{scale}, JPEG q={quality}."
                        ),
                        seed=case_seed,
                        reference=reference,
                        degraded=degraded,
                        steps=steps,
                        recipe_id=f"matrix-s{scale}-j{quality}",
                        expected_scale=float(scale),
                        tags=[
                            "degradation-matrix",
                            f"source:{source_id}",
                            f"scale:{scale}",
                            f"jpeg:{quality}",
                            *base.tags,
                        ],
                    )
                )

    manifest = CorpusManifest(
        id=corpus_id,
        title="Controlled scale × JPEG degradation matrix v1",
        created_at=datetime.now(UTC),
        generator_version=__version__,
        seed=seed,
        cases_per_family=len(scales) * len(jpeg_qualities),
        families=sorted(families),
        cases=cases,
    )
    manifest_path = output_directory / "corpus.json"
    save_corpus(manifest_path, manifest)
    build_corpus_report(manifest_path, manifest)
    return manifest, manifest_path


def _save_case(
    root: Path,
    *,
    case_id: str,
    family: str,
    title: str,
    description: str,
    seed: int,
    reference: Image.Image,
    degraded: Image.Image,
    steps: list[DegradationStep],
    recipe_id: str,
    expected_scale: float,
    tags: list[str],
) -> CorpusCase:
    reference_path = root / "references" / family / f"{case_id}.png"
    input_path = root / "inputs" / family / f"{case_id}.png"
    reference_path.parent.mkdir(parents=True, exist_ok=True)
    input_path.parent.mkdir(parents=True, exist_ok=True)
    # Store LR as PNG of the already JPEG-degraded pixels (stable hashes, no second lossy pass).
    reference.save(reference_path, format="PNG")
    degraded.convert("RGB").save(input_path, format="PNG")

    reference_meta = inspect_image(reference_path)
    input_meta = inspect_image(input_path)
    return CorpusCase(
        id=case_id,
        family=family,
        title=title,
        description=description,
        seed=seed,
        reference_path=reference_path.relative_to(root).as_posix(),
        input_path=input_path.relative_to(root).as_posix(),
        reference_sha256=sha256_file(reference_path),
        input_sha256=sha256_file(input_path),
        reference_width=reference_meta.width,
        reference_height=reference_meta.height,
        input_width=input_meta.width,
        input_height=input_meta.height,
        expected_scale=expected_scale,
        recipe_id=recipe_id,
        degradation_steps=steps,
        rois=_rois_for_size(reference_meta.width, reference_meta.height),
        tags=tags,
        technical_checks=[],
    )


def _rois_for_size(width: int, height: int) -> list[RegionOfInterest]:
    """Scale the smoke default ROIs from a 640×480 canvas."""
    sx = width / 640.0
    sy = height / 480.0

    def box(x: int, y: int, w: int, h: int, roi_id: str, label: str) -> RegionOfInterest:
        rx = max(0, int(round(x * sx)))
        ry = max(0, int(round(y * sy)))
        rw = max(8, int(round(w * sx)))
        rh = max(8, int(round(h * sy)))
        if rx + rw > width:
            rw = max(8, width - rx)
        if ry + rh > height:
            rh = max(8, height - ry)
        return RegionOfInterest(id=roi_id, label=label, x=rx, y=ry, width=rw, height=rh)

    return [
        box(48, 48, 192, 144, "detail-a", "Upper-left"),
        box(224, 144, 192, 192, "detail-b", "Centre"),
        box(400, 288, 192, 144, "detail-c", "Lower-right"),
    ]
