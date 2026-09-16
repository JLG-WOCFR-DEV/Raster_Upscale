"""Import real scanned document images (FUNSD) into an Raster_Upscale corpus.

FUNSD pages become high-resolution references; lab degradations (downsample +
JPEG) produce the LR inputs for controlled super-resolution evaluation.
"""

from __future__ import annotations

import json
import shutil
from datetime import UTC, datetime
from pathlib import Path

from PIL import Image

from raster_upscale import __version__
from raster_upscale.corpus.degradations import apply_degradation
from raster_upscale.corpus.hybrid_rois import word_roi_from_entities
from raster_upscale.corpus.report import build_corpus_report
from raster_upscale.corpus.repository import save_corpus
from raster_upscale.corpus.schema import (
    CorpusCase,
    CorpusManifest,
    DegradationStep,
    RegionOfInterest,
)
from raster_upscale.image.io import inspect_image, sha256_file
from raster_upscale.storage import write_json_atomic

FUNSD_DEFAULT_URL = "https://guillaumejaume.github.io/FUNSD/dataset.zip"
FUNSD_LICENSE_NOTE = (
    "FUNSD is distributed for research / educational / non-commercial use. "
    "See https://guillaumejaume.github.io/FUNSD/ and cite Jaume et al., ICDAR-OST 2019. "
    "Source images derive from RVL-CDIP / IIT-CDIP (noisy scans). "
    "Do not redistribute commercially without checking upstream terms."
)


def _extract_annotation_text(annotation_path: Path) -> str:
    data = json.loads(annotation_path.read_text(encoding="utf-8"))
    parts: list[str] = []
    for entity in data.get("form") or []:
        text = str(entity.get("text") or "").strip()
        if text:
            parts.append(text)
    return " ".join(parts)


def _form_rois(
    width: int,
    height: int,
    *,
    annotation: dict | None,
    roi_id: str,
    label: str,
    scale: float = 1.0,
) -> list[RegionOfInterest]:
    rois = _rois_for_size(width, height)
    entities = list((annotation or {}).get("form") or [])
    word = word_roi_from_entities(
        entities,
        image_width=width,
        image_height=height,
        roi_id=roi_id,
        label=label,
        scale=scale,
    )
    if word is not None:
        rois.append(word)
    return rois


def _rois_for_size(width: int, height: int) -> list[RegionOfInterest]:
    """Three crops scaled from a 640×480 template."""
    sx = width / 640.0
    sy = height / 480.0

    def box(x: int, y: int, w: int, h: int, roi_id: str, label: str) -> RegionOfInterest:
        rx = max(0, min(width - 8, int(round(x * sx))))
        ry = max(0, min(height - 8, int(round(y * sy))))
        rw = max(8, min(width - rx, int(round(w * sx))))
        rh = max(8, min(height - ry, int(round(h * sy))))
        return RegionOfInterest(id=roi_id, label=label, x=rx, y=ry, width=rw, height=rh)

    return [
        box(48, 48, 192, 144, "detail-a", "Upper-left"),
        box(224, 144, 192, 192, "detail-b", "Centre"),
        box(400, 288, 192, 144, "detail-c", "Lower-right"),
    ]


def discover_funsd_images(funsd_root: Path) -> list[Path]:
    """Return sorted FUNSD PNG paths under training+testing images/."""
    root = funsd_root.resolve()
    candidates: list[Path] = []
    for sub in (
        root / "dataset" / "training_data" / "images",
        root / "dataset" / "testing_data" / "images",
        root / "training_data" / "images",
        root / "testing_data" / "images",
        root / "images",
    ):
        if sub.is_dir():
            candidates.extend(sorted(sub.glob("*.png")))
    # de-dupe
    seen: set[str] = set()
    unique: list[Path] = []
    for path in candidates:
        if path.name.startswith("._"):
            continue
        if path.name in seen:
            continue
        seen.add(path.name)
        unique.append(path)
    return unique


def annotation_for_image(image_path: Path) -> Path | None:
    """Map images/foo.png → ../annotations/foo.json if present."""
    stem = image_path.stem
    for name in ("annotations", "annotation"):
        candidate = image_path.parent.parent / name / f"{stem}.json"
        if candidate.is_file():
            return candidate
    return None


def generate_scanned_forms_corpus(
    output_directory: Path,
    *,
    funsd_root: Path,
    limit: int = 12,
    scales: tuple[int, ...] = (2, 4),
    jpeg_qualities: tuple[int, ...] = (50,),
    seed: int = 20260805,
    overwrite: bool = False,
    corpus_id: str = "scanned-forms-v1",
    prefer_split: str = "training",
) -> tuple[CorpusManifest, Path, dict]:
    """Build a lab corpus from FUNSD scanned pages."""
    if limit < 1:
        raise ValueError("limit must be >= 1")
    images = discover_funsd_images(funsd_root)
    if not images:
        raise FileNotFoundError(f"No FUNSD images under {funsd_root}")

    if prefer_split == "training":
        preferred = [p for p in images if "training_data" in p.parts]
        if preferred:
            images = preferred
    elif prefer_split == "testing":
        preferred = [p for p in images if "testing_data" in p.parts]
        if preferred:
            images = preferred

    images = images[:limit]

    output_directory = output_directory.resolve()
    if output_directory.exists() and any(output_directory.iterdir()):
        if not overwrite:
            raise FileExistsError(
                f"Corpus directory is not empty: {output_directory}; use --overwrite"
            )
        shutil.rmtree(output_directory)
    output_directory.mkdir(parents=True, exist_ok=True)
    (output_directory / "source-annotations").mkdir(parents=True, exist_ok=True)

    cases: list[CorpusCase] = []
    families: set[str] = set()
    inventory: list[dict] = []
    case_index = 0

    for image_path in images:
        with Image.open(image_path) as im:
            reference = im.convert("RGB")
            reference.load()
        ann_path = annotation_for_image(image_path)
        annotation = (
            json.loads(ann_path.read_text(encoding="utf-8")) if ann_path else None
        )
        ann_text = _extract_annotation_text(ann_path) if ann_path else ""
        # copy annotation for provenance / offline OCR GT
        if ann_path:
            dest_ann = output_directory / "source-annotations" / f"{image_path.stem}.json"
            shutil.copy2(ann_path, dest_ann)
        stem = image_path.stem.replace("_", "-").lower()
        # keep case ids pattern-safe
        safe_stem = "".join(ch if ch.isalnum() or ch == "-" else "-" for ch in stem)
        safe_stem = safe_stem.strip("-")[:40] or f"page-{case_index:03d}"

        for scale in scales:
            for quality in jpeg_qualities:
                case_seed = seed + case_index * 101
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
                case_id = f"funsd-{safe_stem}-s{scale}-j{quality}"
                family = "scanned-form"
                families.add(family)

                ref_rel = Path("references") / family / f"{case_id}.png"
                in_rel = Path("inputs") / family / f"{case_id}.png"
                ref_path = output_directory / ref_rel
                in_path = output_directory / in_rel
                ref_path.parent.mkdir(parents=True, exist_ok=True)
                in_path.parent.mkdir(parents=True, exist_ok=True)
                reference.save(ref_path, format="PNG")
                degraded.save(in_path, format="PNG")

                ref_meta = inspect_image(ref_path)
                in_meta = inspect_image(in_path)
                cases.append(
                    CorpusCase(
                        id=case_id,
                        family=family,
                        title=f"FUNSD {image_path.stem} · ×{scale} · JPEG{quality}",
                        description=(
                            "Real scanned form from FUNSD (noisy office scan). "
                            f"Lab degradation: Lanczos ×{scale} then JPEG q={quality}."
                        ),
                        seed=case_seed,
                        reference_path=str(ref_rel).replace("\\", "/"),
                        input_path=str(in_rel).replace("\\", "/"),
                        reference_sha256=sha256_file(ref_path),
                        input_sha256=sha256_file(in_path),
                        reference_width=ref_meta.width,
                        reference_height=ref_meta.height,
                        input_width=in_meta.width,
                        input_height=in_meta.height,
                        expected_scale=float(scale),
                        recipe_id=f"funsd-s{scale}-j{quality}",
                        degradation_steps=steps,
                        rois=_form_rois(
                            ref_meta.width,
                            ref_meta.height,
                            annotation=annotation,
                            roi_id="word-funsd",
                            label="Mot réel FUNSD",
                        ),
                        tags=[
                            "scanned",
                            "funsd",
                            "form",
                            f"source:{image_path.stem}",
                            f"scale:{scale}",
                            f"jpeg:{quality}",
                            "non-commercial-research",
                        ],
                        technical_checks=[],
                    )
                )
                inventory.append(
                    {
                        "case_id": case_id,
                        "source_image": image_path.name,
                        "source_annotation": ann_path.name if ann_path else None,
                        "annotation_text_chars": len(ann_text),
                        "annotation_text_preview": ann_text[:200],
                        "scale": scale,
                        "jpeg": quality,
                    }
                )

    manifest = CorpusManifest(
        id=corpus_id,
        title="Scanned forms v1 (FUNSD subset + lab degradations)",
        created_at=datetime.now(UTC),
        generator_version=__version__,
        seed=seed,
        cases_per_family=max(1, len(cases) // max(1, len(families))),
        families=sorted(families),
        cases=cases,
    )
    manifest_path = output_directory / "corpus.json"
    save_corpus(manifest_path, manifest)
    build_corpus_report(manifest_path, manifest)

    provenance = {
        "schema_version": 1,
        "corpus_id": corpus_id,
        "source": "FUNSD",
        "source_url": FUNSD_DEFAULT_URL,
        "citation": (
            "G. Jaume, H. K. Ekenel, J. Thiran, "
            '"FUNSD: A Dataset for Form Understanding in Noisy Scanned Documents," '
            "ICDAR-OST 2019."
        ),
        "license_note": FUNSD_LICENSE_NOTE,
        "funsd_root": str(funsd_root.resolve()),
        "pages_selected": len(images),
        "cases": len(cases),
        "scales": list(scales),
        "jpeg_qualities": list(jpeg_qualities),
        "inventory": inventory,
        "generated_at": datetime.now(UTC).isoformat(),
        "generator_version": __version__,
    }
    write_json_atomic(output_directory / "PROVENANCE.json", provenance)
    (output_directory / "LICENSE_NOTE.txt").write_text(
        FUNSD_LICENSE_NOTE + "\n", encoding="utf-8"
    )
    return manifest, manifest_path, provenance
