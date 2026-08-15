#!/usr/bin/env python3
"""Generate a small French text/UI synthetic corpus for OCR-focused lab runs."""

from __future__ import annotations

import argparse
import shutil
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from raster_upscale import __version__
from raster_upscale.corpus.degradations import apply_degradation
from raster_upscale.corpus.repository import save_corpus
from raster_upscale.corpus.schema import (
    CorpusCase,
    CorpusManifest,
    DegradationStep,
    RegionOfInterest,
)
from raster_upscale.image.io import inspect_image, sha256_file


def _font(size: int) -> ImageFont.ImageFont:
    for name in (
        "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/Library/Fonts/Arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ):
        path = Path(name)
        if path.is_file():
            return ImageFont.truetype(str(path), size=size)
    return ImageFont.load_default()


def _render_french_document(variant: int, rng: np.random.Generator) -> Image.Image:
    image = Image.new("RGB", (640, 480), (248, 248, 244))
    draw = ImageDraw.Draw(image)
    title = _font(28)
    body = _font(18)
    small = _font(14)

    lines = [
        "Laboratoire de super-résolution",
        f"Rapport de fidélité · échantillon {variant:02d}",
        "ABCDEFGHIJKLMNOPQRSTUVWXYZ",
        "abcdefghijklmnopqrstuvwxyz",
        "0123456789 ÀÂÄÉÈÊËÎÏÔÙÛÜÇ àâäéèêëîïôùûüç",
        "Phrase: Le vif renard brun saute par-dessus le chien paresseux.",
        "UI: Fichier  Édition  Affichage  Aide",
        "Boutons: [Annuler]  [Enregistrer]  [Exporter…]",
        f"Échelle ×4 · graine {int(rng.integers(1000, 9999))}",
    ]
    y = 28
    draw.text((28, y), lines[0], fill=(24, 24, 24), font=title)
    y += 42
    for line in lines[1:]:
        draw.text((28, y), line, fill=(32, 32, 32), font=body if y < 280 else small)
        y += 34 if y < 280 else 28
    # Decorative panel mimicking a French settings sheet.
    draw.rectangle((28, 360, 612, 450), outline=(80, 80, 80), width=2)
    draw.text((40, 372), "Paramètres d’export", fill=(20, 20, 20), font=body)
    draw.text((40, 404), "Qualité: Haute · Format: PNG · Métadonnées: Oui", fill=(40, 40, 40), font=small)
    return image


def generate_french_text_corpus(
    output_directory: Path,
    *,
    seed: int = 20260804,
    cases: int = 4,
    overwrite: bool = False,
) -> tuple[CorpusManifest, Path]:
    output_directory = output_directory.resolve()
    if output_directory.exists() and any(output_directory.iterdir()):
        if not overwrite:
            raise FileExistsError(f"Directory not empty: {output_directory}")
        shutil.rmtree(output_directory)
    output_directory.mkdir(parents=True, exist_ok=True)

    case_records: list[CorpusCase] = []
    for index in range(1, cases + 1):
        case_seed = seed + index * 97
        rng = np.random.default_rng(case_seed)
        reference = _render_french_document(index, rng)
        steps = [
            DegradationStep(
                operation="downsample",
                parameters={"factor": 4.0, "resample": "bicubic"},
            ),
            DegradationStep(
                operation="jpeg_roundtrip",
                parameters={"quality": 55 + index * 3, "subsampling": 2},
            ),
        ]
        degraded = apply_degradation(reference, steps, seed=case_seed + 3)
        case_id = f"french-text-{index:02d}"
        case_dir = output_directory / case_id
        case_dir.mkdir(parents=True, exist_ok=True)
        ref_path = case_dir / "reference.png"
        in_path = case_dir / "input.png"
        reference.save(ref_path)
        degraded.save(in_path)
        ref_meta = inspect_image(ref_path)
        in_meta = inspect_image(in_path)
        rois = [
            RegionOfInterest(id="title", label="Titre", x=20, y=20, width=580, height=90),
            RegionOfInterest(id="accents", label="Accents", x=20, y=150, width=580, height=50),
            RegionOfInterest(id="ui", label="UI FR", x=20, y=350, width=580, height=100),
        ]
        case_records.append(
            CorpusCase(
                id=case_id,
                family="french-text",
                title=f"Texte français · {index:02d}",
                description="Synthetic French document/UI for OCR consistency tests.",
                seed=case_seed,
                reference_path=ref_path.relative_to(output_directory).as_posix(),
                input_path=in_path.relative_to(output_directory).as_posix(),
                reference_sha256=sha256_file(ref_path),
                input_sha256=sha256_file(in_path),
                reference_width=ref_meta.width,
                reference_height=ref_meta.height,
                input_width=in_meta.width,
                input_height=in_meta.height,
                expected_scale=4.0,
                recipe_id=f"french-text-v{index}",
                degradation_steps=steps,
                rois=rois,
                tags=["french", "text", "ocr", "document", "ui"],
            )
        )

    manifest = CorpusManifest(
        id="french-text-v1",
        title="French synthetic text/UI corpus v1",
        created_at=datetime.now(UTC),
        generator_version=__version__,
        seed=seed,
        cases_per_family=cases,
        families=["french-text"],
        cases=case_records,
    )
    path = output_directory / "corpus.json"
    save_corpus(path, manifest)
    return manifest, path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("corpus/french-text-v1"))
    parser.add_argument("--cases", type=int, default=4)
    parser.add_argument("--seed", type=int, default=20260804)
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()
    manifest, path = generate_french_text_corpus(
        args.output,
        seed=args.seed,
        cases=args.cases,
        overwrite=args.overwrite,
    )
    print(f"Corpus: {manifest.id}")
    print(f"Cases:  {len(manifest.cases)}")
    print(f"Manifest: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
