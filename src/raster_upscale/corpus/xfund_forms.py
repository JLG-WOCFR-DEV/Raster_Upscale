"""Import XFUND multilingual forms (French split) into an Raster_Upscale corpus.

XFUND is a FUNSD-style multilingual form benchmark (LayoutXLM / Xu et al.).
French pages are real form scans with human-labeled text entities.
"""

from __future__ import annotations

import json
import shutil
from datetime import UTC, datetime
from pathlib import Path

from PIL import Image

from raster_upscale import __version__
from raster_upscale.corpus.degradations import apply_degradation
from raster_upscale.corpus.report import build_corpus_report
from raster_upscale.corpus.repository import save_corpus
from raster_upscale.corpus.schema import (
    CorpusCase,
    CorpusManifest,
    DegradationStep,
    RegionOfInterest,
)
from raster_upscale.image.io import inspect_image, sha256_file

XFUND_FR_VAL_ZIP = (
    "https://github.com/doc-analysis/XFUND/releases/download/v1.0/fr.val.zip"
)
XFUND_FR_VAL_JSON = (
    "https://github.com/doc-analysis/XFUND/releases/download/v1.0/fr.val.json"
)
XFUND_LICENSE_NOTE = (
    "XFUND (Xu et al., Findings of ACL 2022 / LayoutXLM) is a research benchmark "
    "for multilingual form understanding. See https://github.com/doc-analysis/XFUND "
    "and Microsoft LayoutXLM terms. Use for research/evaluation; check upstream "
    "before commercial redistribution."
)


def _entity_text(document_entities: list[dict]) -> str:
    parts: list[str] = []
    for entity in document_entities:
        text = str(entity.get("text") or "").strip()
        if text:
            parts.append(text)
    return " ".join(parts)


def _rois_for_size(width: int, height: int) -> list[RegionOfInterest]:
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


def generate_xfund_fr_corpus(
    output_directory: Path,
    *,
    images_dir: Path,
    annotations_json: Path,
    limit: int = 8,
    scales: tuple[int, ...] = (2, 4),
    jpeg_qualities: tuple[int, ...] = (50,),
    seed: int = 20260805,
    overwrite: bool = False,
    corpus_id: str = "scanned-forms-fr-v1",
) -> tuple[CorpusManifest, Path, dict]:
    """Build a French scanned-forms corpus from XFUND fr.val."""
    data = json.loads(annotations_json.read_text(encoding="utf-8"))
    documents = list(data.get("documents") or [])
    if not documents:
        raise ValueError(f"No documents in {annotations_json}")

    output_directory = output_directory.resolve()
    if output_directory.exists() and any(output_directory.iterdir()):
        if not overwrite:
            raise FileExistsError(
                f"Corpus directory is not empty: {output_directory}; use --overwrite"
            )
        shutil.rmtree(output_directory)
    output_directory.mkdir(parents=True, exist_ok=True)
    ann_out = output_directory / "source-annotations"
    ann_out.mkdir(parents=True, exist_ok=True)

    cases: list[CorpusCase] = []
    inventory: list[dict] = []
    case_index = 0
    selected = documents[:limit]

    for doc in selected:
        doc_id = str(doc.get("id") or f"fr-{case_index}")
        fname = (doc.get("img") or {}).get("fname") or f"{doc_id}.jpg"
        image_path = images_dir / fname
        if not image_path.is_file():
            # try without path prefix
            image_path = images_dir / Path(fname).name
        if not image_path.is_file():
            continue
        with Image.open(image_path) as im:
            reference = im.convert("RGB")
            reference.load()
        entities = list(doc.get("document") or [])
        gt_text = _entity_text(entities)
        # store slim annotation for GT OCR
        (ann_out / f"{doc_id}.json").write_text(
            json.dumps({"form": entities, "id": doc_id, "lang": "fr"}, ensure_ascii=False),
            encoding="utf-8",
        )
        safe = "".join(ch if ch.isalnum() or ch == "-" else "-" for ch in doc_id).strip("-")

        for scale in scales:
            for quality in jpeg_qualities:
                case_seed = seed + case_index * 103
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
                case_id = f"xfund-fr-{safe}-s{scale}-j{quality}"
                family = "scanned-form-fr"
                ref_rel = Path("references") / family / f"{case_id}.png"
                in_rel = Path("inputs") / family / f"{case_id}.png"
                ref_path = output_directory / ref_rel
                in_path = output_directory / in_rel
                ref_path.parent.mkdir(parents=True, exist_ok=True)
                in_path.parent.mkdir(parents=True, exist_ok=True)
                # Resize very large pages for lab practicality (keep aspect, max long side 1600)
                ref_save = reference
                max_side = max(reference.size)
                if max_side > 1600:
                    scale_img = 1600 / max_side
                    ref_save = reference.resize(
                        (
                            max(1, int(reference.width * scale_img)),
                            max(1, int(reference.height * scale_img)),
                        ),
                        Image.Resampling.LANCZOS,
                    )
                    degraded = apply_degradation(ref_save, steps, seed=case_seed)
                ref_save.save(ref_path, format="PNG")
                degraded.save(in_path, format="PNG")
                ref_meta = inspect_image(ref_path)
                in_meta = inspect_image(in_path)
                cases.append(
                    CorpusCase(
                        id=case_id,
                        family=family,
                        title=f"XFUND-FR {doc_id} · ×{scale} · JPEG{quality}",
                        description=(
                            "French scanned form from XFUND val split. "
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
                        recipe_id=f"xfund-fr-s{scale}-j{quality}",
                        degradation_steps=steps,
                        rois=_rois_for_size(ref_meta.width, ref_meta.height),
                        tags=[
                            "scanned",
                            "xfund",
                            "french",
                            "form",
                            f"source:{doc_id}",
                            f"scale:{scale}",
                            f"jpeg:{quality}",
                            "research-benchmark",
                        ],
                        technical_checks=[],
                    )
                )
                inventory.append(
                    {
                        "case_id": case_id,
                        "source_id": doc_id,
                        "source_image": fname,
                        "annotation_text_chars": len(gt_text),
                        "annotation_text_preview": gt_text[:200],
                        "scale": scale,
                        "jpeg": quality,
                    }
                )

    if not cases:
        raise RuntimeError("No XFUND cases were generated; check images_dir mapping")

    manifest = CorpusManifest(
        id=corpus_id,
        title="Scanned French forms v1 (XFUND fr.val subset + lab degradations)",
        created_at=datetime.now(UTC),
        generator_version=__version__,
        seed=seed,
        cases_per_family=max(1, len(cases)),
        families=["scanned-form-fr"],
        cases=cases,
    )
    manifest_path = output_directory / "corpus.json"
    save_corpus(manifest_path, manifest)
    build_corpus_report(manifest_path, manifest)
    provenance = {
        "schema_version": 1,
        "corpus_id": corpus_id,
        "source": "XFUND fr.val",
        "source_zip_url": XFUND_FR_VAL_ZIP,
        "source_json_url": XFUND_FR_VAL_JSON,
        "citation": (
            "Y. Xu et al., LayoutXLM / XFUND, Findings of ACL 2022. "
            "https://github.com/doc-analysis/XFUND"
        ),
        "license_note": XFUND_LICENSE_NOTE,
        "images_dir": str(images_dir.resolve()),
        "annotations_json": str(annotations_json.resolve()),
        "pages_selected": len(selected),
        "cases": len(cases),
        "scales": list(scales),
        "jpeg_qualities": list(jpeg_qualities),
        "inventory": inventory,
        "generated_at": datetime.now(UTC).isoformat(),
        "generator_version": __version__,
        "note": "Reference images capped at long-side 1600px for lab runtime.",
    }
    (output_directory / "PROVENANCE.json").write_text(
        json.dumps(provenance, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (output_directory / "LICENSE_NOTE.txt").write_text(
        XFUND_LICENSE_NOTE + "\n", encoding="utf-8"
    )
    return manifest, manifest_path, provenance
