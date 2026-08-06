"""Face identity metrics — skip when facenet-pytorch is not installed."""

from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from raster_upscale.metrics import face as face_mod


def _has_facenet() -> bool:
    try:
        face_mod._load_resnet()
        return True
    except face_mod.FaceMetricError:
        return False


pytestmark = pytest.mark.skipif(not _has_facenet(), reason="facenet-pytorch not installed")


def _synthetic_face(path: Path, *, shift: int = 0) -> None:
    image = Image.new("RGB", (120, 140), (40, 40, 50))
    draw = ImageDraw.Draw(image)
    # crude face-like oval
    draw.ellipse((20 + shift, 15, 100 + shift, 115), fill=(210, 170, 140))
    draw.ellipse((40 + shift, 45, 52 + shift, 58), fill=(30, 30, 30))
    draw.ellipse((68 + shift, 45, 80 + shift, 58), fill=(30, 30, 30))
    draw.arc((42 + shift, 70, 78 + shift, 95), start=20, end=160, fill=(120, 60, 60), width=3)
    image.save(path)


def test_identical_crops_high_cosine(tmp_path: Path) -> None:
    path = tmp_path / "face.png"
    _synthetic_face(path)
    metrics = face_mod.compute_face_identity_metrics(path, path)
    assert metrics["face_cosine_similarity"] > 0.99
    assert metrics["face_l2_distance"] < 0.05
    assert metrics["face_embedding_dim"] == 512


def test_shifted_face_lower_than_identical(tmp_path: Path) -> None:
    ref = tmp_path / "ref.png"
    out = tmp_path / "out.png"
    _synthetic_face(ref, shift=0)
    _synthetic_face(out, shift=8)
    same = face_mod.compute_face_identity_metrics(ref, ref)
    diff = face_mod.compute_face_identity_metrics(out, ref)
    assert diff["face_cosine_similarity"] < same["face_cosine_similarity"]
