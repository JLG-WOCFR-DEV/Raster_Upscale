"""Optional face-identity metrics via pretrained FaceNet embeddings.

Requires optional dependency group ``face`` (``facenet-pytorch`` + ``torch``).
Portrait ROIs are embedded as whole crops (no MTCNN required) so synthetic
smoke faces still produce a comparable identity distance.

Higher cosine similarity is better (closer identity to the known reference).
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

FACE_EMBED_SIZE = 160
FACE_BACKEND = "facenet-pytorch/InceptionResnetV1-vggface2"


class FaceMetricError(RuntimeError):
    """Raised when face metrics cannot be computed."""


@lru_cache(maxsize=1)
def _load_resnet() -> Any:
    try:
        import torch
        from facenet_pytorch import InceptionResnetV1
    except ImportError as exc:
        raise FaceMetricError(
            "facenet-pytorch (and torch) required. Install with: pip install -e '.[face]'"
        ) from exc

    device = torch.device("cpu")
    model = InceptionResnetV1(pretrained="vggface2").eval().to(device)
    return model, device, torch


def _image_to_tensor(image: Image.Image, torch: Any, device: Any) -> Any:
    rgb = image.convert("RGB").resize(
        (FACE_EMBED_SIZE, FACE_EMBED_SIZE), Image.Resampling.BILINEAR
    )
    arr = np.asarray(rgb, dtype=np.float32) / 255.0
    # facenet_pytorch convention: scale to [-1, 1]
    arr = (arr - 0.5) * 2.0
    tensor = torch.from_numpy(arr).permute(2, 0, 1).unsqueeze(0).to(device)
    return tensor


def embed_face_crop(image_path: Path) -> np.ndarray:
    """Return L2-normalized FaceNet embedding for an image crop."""
    model, device, torch = _load_resnet()
    with Image.open(image_path) as image:
        tensor = _image_to_tensor(image, torch, device)
    with torch.inference_mode():
        embedding = model(tensor).detach().cpu().numpy().reshape(-1)
    norm = float(np.linalg.norm(embedding))
    if norm == 0.0:
        raise FaceMetricError(f"Zero embedding for {image_path}")
    return (embedding / norm).astype(np.float64)


def compute_face_identity_metrics(
    output_path: Path,
    reference_path: Path,
) -> dict[str, Any]:
    """Compare output vs reference face embeddings on already-cropped ROIs.

    Returns cosine similarity (higher better), L2 distance (lower better),
    and backend identifier. Does not claim biometric verification accuracy.
    """
    output_emb = embed_face_crop(output_path)
    reference_emb = embed_face_crop(reference_path)
    cosine = float(np.dot(output_emb, reference_emb))
    l2 = float(np.linalg.norm(output_emb - reference_emb))
    return {
        "face_cosine_similarity": round(cosine, 6),
        "face_l2_distance": round(l2, 6),
        "face_embedding_backend": FACE_BACKEND,
        "face_embedding_dim": int(output_emb.shape[0]),
    }
