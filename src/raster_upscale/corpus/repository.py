from __future__ import annotations

import json
from pathlib import Path

from PIL import Image

from raster_upscale.corpus.schema import CorpusManifest, CorpusPathError
from raster_upscale.image.io import sha256_file


class CorpusError(RuntimeError):
    pass


def load_corpus(path: Path) -> CorpusManifest:
    try:
        return CorpusManifest.model_validate_json(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise CorpusError(f"Invalid corpus manifest {path}: {exc}") from exc


def save_corpus(path: Path, manifest: CorpusManifest) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(manifest.model_dump(mode="json"), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def validate_corpus_files(path: Path, manifest: CorpusManifest) -> list[str]:
    errors: list[str] = []
    seen: set[str] = set()
    for case in manifest.cases:
        if case.id in seen:
            errors.append(f"duplicate case id: {case.id}")
        seen.add(case.id)
        resolved: list[tuple[str, Path, str, tuple[int, int]]] = []
        for role, resolver, expected_hash, expected_size in (
            (
                "reference",
                case.resolve_reference,
                case.reference_sha256,
                (case.reference_width, case.reference_height),
            ),
            (
                "input",
                case.resolve_input,
                case.input_sha256,
                (case.input_width, case.input_height),
            ),
        ):
            try:
                artifact = resolver(path)
            except CorpusPathError as exc:
                errors.append(f"{case.id}: {role} {exc}")
                continue
            resolved.append((role, artifact, expected_hash, expected_size))

        for role, artifact, expected_hash, expected_size in resolved:
            if not artifact.is_file():
                errors.append(f"{case.id}: missing {role} file {artifact}")
                continue
            if sha256_file(artifact) != expected_hash:
                errors.append(f"{case.id}: {role} SHA-256 mismatch")
            with Image.open(artifact) as image:
                if image.size != expected_size:
                    errors.append(f"{case.id}: {role} size {image.size} != {expected_size}")
        for roi in case.rois:
            if roi.x + roi.width > case.reference_width:
                errors.append(f"{case.id}: ROI '{roi.id}' exceeds width")
            if roi.y + roi.height > case.reference_height:
                errors.append(f"{case.id}: ROI '{roi.id}' exceeds height")
    return errors
