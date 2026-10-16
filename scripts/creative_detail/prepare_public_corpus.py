"""Prepare the creative-detail public corpus offline.

The source lock is authoritative for crops, ROIs, splits, seeds, hashes, and
licence facts. This tool checks those facts against local files, copies the
original bytes, and writes study artifacts. It does not use the network, does
not import the application, and does not overwrite an existing output.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import os
import platform
import re
import shutil
import stat
import sys
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any, NoReturn

import PIL
from PIL import Image, UnidentifiedImageError

LOCK_SCHEMA = "creative-detail-source-lock-v1"
STUDY_SCHEMA = "creative-detail-study-v1"
STUDY_ID = "creative-detail-public-v1"
REFERENCE_MANIFEST_ID = "creative-detail-public-v1-reference"
RECIPE_ID = "creative-detail-reference-lanczos05-jpeg75-ss2-v1"

CASE_COUNT = 12
PER_STRATUM = 6
PILOTS_PER_STRATUM = 2
VALIDATION_PER_STRATUM = 4
REFERENCE_MULTIPLE = 64
REFERENCE_MIN = 512
REFERENCE_MAX = 1024
NATIVE_LR_MULTIPLE = 32
NATIVE_LR_MIN = 256
NATIVE_LR_MAX = 512
OUTPUT_SCALE = 2
JPEG_QUALITY = 75
JPEG_SUBSAMPLING = 2
PNG_COMPRESS_LEVEL = 6
ROI_COUNT = 2
ROI_IDS = ("eyes-lashes", "skin")
ROI_LABELS = {
    "eyes-lashes": "Eyes and eyelashes",
    "skin": "Skin",
}
MANIFEST_SEED = 0
SEED_MAX = 0xFFFFFFFF
READ_CHUNK = 1024 * 1024

REQUIRED_CASE_KEYS = frozenset(
    {
        "case_id",
        "identity_group",
        "split",
        "stratum",
        "source_path",
        "source_sha256",
        "source_width",
        "source_height",
        "source_mode",
        "crop_xywh",
        "expected_output_width",
        "expected_output_height",
        "rois",
        "provenance",
        "seed",
    }
)
LOCK_TEXT_FIELDS = (
    "created_at",
    "protocol",
    "source_root",
    "study_scope",
    "selection",
    "roi_basis",
)
EXPECTED_SPLITS = ["pilot"] * PILOTS_PER_STRATUM + ["validation"] * VALIDATION_PER_STRATUM
EXPECTED_COUNTS = {
    "cases": CASE_COUNT,
    "reference": PER_STRATUM,
    "native_lr": PER_STRATUM,
    "pilot": PILOTS_PER_STRATUM * 2,
    "validation": VALIDATION_PER_STRATUM * 2,
}
TECHNICAL_CHECKS = [
    "source sha256 matches lock",
    "native rgb8 crop",
    "exif orientation not applied",
    "icc profile not applied",
    "lanczos scale 0.5",
    "jpeg quality 75 subsampling 2 in memory",
    "input png is the decoded jpeg",
    "two rois inside expected output",
]

_CASE_ID = re.compile(r"(?:hr|lr)-0[1-6]\Z")
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_IDENTITY = re.compile(r"[a-z0-9][a-z0-9-]*\Z")
_SOURCE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\Z")


class CorpusPreparationError(Exception):
    """The corpus was refused before publication."""


def fail(message: str) -> NoReturn:
    raise CorpusPreparationError(message)


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        with path.open("rb") as handle:
            while True:
                chunk = handle.read(READ_CHUNK)
                if not chunk:
                    break
                digest.update(chunk)
    except OSError as exc:
        raise CorpusPreparationError(f"cannot read {path}: {exc}") from exc
    return digest.hexdigest()


def write_bytes(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as handle:
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())


def write_json(path: Path, payload: Any) -> None:
    encoded = (
        json.dumps(
            payload,
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
        + b"\n"
    )
    write_bytes(path, encoded)


def fsync_dir(path: Path) -> None:
    # Windows does not support opening directory handles with os.open.
    if os.name == "nt":
        return
    descriptor = os.open(path, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            fail(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def load_lock(path: Path) -> tuple[bytes, str, dict[str, Any]]:
    try:
        resolved = path.resolve(strict=True)
    except OSError as exc:
        raise CorpusPreparationError(f"lock cannot be read: {path}") from exc
    if not stat.S_ISREG(resolved.stat().st_mode):
        fail("lock is not a regular file")
    payload = resolved.read_bytes()
    digest = sha256_bytes(payload)
    try:
        text = payload.decode("utf-8")
    except UnicodeError as exc:
        raise CorpusPreparationError("lock is not UTF-8") from exc
    try:
        parsed = json.loads(text, object_pairs_hook=reject_duplicate_keys)
    except json.JSONDecodeError as exc:
        raise CorpusPreparationError(f"lock is not valid JSON: {exc}") from exc
    if not isinstance(parsed, dict):
        fail("lock must be a JSON object")
    return payload, digest, parsed


def require_int(value: Any, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        fail(f"{label} must be an integer")
    return value


def require_sha256(value: Any, label: str) -> str:
    if not isinstance(value, str) or _SHA256.fullmatch(value) is None:
        fail(f"{label} must be 64 lowercase hex characters")
    return value


def require_text(value: Any, label: str) -> str:
    if not isinstance(value, str) or value == "":
        fail(f"{label} must be a non-empty string")
    return value


def assert_relative_artifact(path: str, label: str) -> None:
    if not isinstance(path, str) or path == "" or path.strip() != path:
        fail(f"{label}: artifact path must stay under the output")
    posix = PurePosixPath(path)
    windows = PureWindowsPath(path)
    if (
        posix.is_absolute()
        or windows.is_absolute()
        or windows.drive
        or "\\" in path
        or ".." in posix.parts
        or any(part in {"", ".", ".."} for part in posix.parts)
    ):
        fail(f"{label}: artifact path must stay under the output")


def confine_source(root: Path, relative: str, label: str) -> Path:
    if (
        not isinstance(relative, str)
        or relative != Path(relative).name
        or "/" in relative
        or "\\" in relative
        or _SOURCE_NAME.fullmatch(relative) is None
    ):
        fail(f"{label}: source path must be a single file name under the source root")
    candidate = root / relative
    try:
        resolved = candidate.resolve(strict=True)
        resolved.relative_to(root)
    except (OSError, ValueError) as exc:
        raise CorpusPreparationError(f"{label}: source path escapes the source root") from exc
    if not stat.S_ISREG(resolved.stat().st_mode):
        fail(f"{label}: source is not a regular file")
    return resolved


def resolve_directory(path: Path) -> Path:
    try:
        resolved = path.resolve(strict=True)
    except OSError as exc:
        raise CorpusPreparationError(f"source root cannot be read: {path}") from exc
    if not resolved.is_dir():
        fail("source root is not a directory")
    return resolved


def output_destination(path: Path) -> Path:
    if path.name in {"", ".", ".."}:
        fail("output directory name is invalid")
    if os.path.lexists(path):
        fail(f"output already exists: {path}")
    absolute = Path(os.path.abspath(path))
    if os.path.lexists(absolute):
        fail(f"output already exists: {absolute}")
    return absolute


def require_lanczos() -> Any:
    resampling = getattr(Image, "Resampling", None)
    if resampling is None or not hasattr(resampling, "LANCZOS"):
        fail("Pillow must provide Image.Resampling.LANCZOS")
    return resampling.LANCZOS


def validate_provenance(provenance: Any, label: str) -> None:
    if not isinstance(provenance, dict):
        fail(f"{label}: provenance must be an object")
    require_text(provenance.get("author"), f"{label} author")
    require_text(provenance.get("license"), f"{label} license")
    require_text(provenance.get("use_scope"), f"{label} use_scope")
    if provenance.get("redistribute_in_study") is not False:
        fail(f"{label}: redistribute_in_study must be false")


def validate_geometry(
    stratum: str,
    crop: list[int],
    source_size: tuple[int, int],
    expected: tuple[int, int],
    label: str,
) -> None:
    origin_x, origin_y, width, height = crop
    source_w, source_h = source_size
    if (
        origin_x < 0
        or origin_y < 0
        or width <= 0
        or height <= 0
        or origin_x + width > source_w
        or origin_y + height > source_h
    ):
        fail(f"{label}: crop exceeds the source")
    expected_w, expected_h = expected
    if stratum == "reference":
        if width % REFERENCE_MULTIPLE or height % REFERENCE_MULTIPLE:
            fail(f"{label}: reference crop must be a multiple of {REFERENCE_MULTIPLE}")
        if not (
            REFERENCE_MIN <= width <= REFERENCE_MAX and REFERENCE_MIN <= height <= REFERENCE_MAX
        ):
            fail(f"{label}: reference crop must be between 512 and 1024")
        if (expected_w, expected_h) != (width, height):
            fail(f"{label}: expected output must equal the reference crop")
        return
    if width % NATIVE_LR_MULTIPLE or height % NATIVE_LR_MULTIPLE:
        fail(f"{label}: native LR crop must be a multiple of {NATIVE_LR_MULTIPLE}")
    if not (NATIVE_LR_MIN <= width <= NATIVE_LR_MAX and NATIVE_LR_MIN <= height <= NATIVE_LR_MAX):
        fail(f"{label}: native LR crop must be between 256 and 512")
    if (expected_w, expected_h) != (width * OUTPUT_SCALE, height * OUTPUT_SCALE):
        fail(f"{label}: expected output must be exactly ×2 the native crop")


def validate_rois(rois: Any, output_size: tuple[int, int], label: str) -> None:
    if not isinstance(rois, list) or len(rois) != ROI_COUNT:
        fail(f"{label}: expected {ROI_COUNT} ROIs")
    seen: list[str] = []
    out_w, out_h = output_size
    for index, roi in enumerate(rois):
        if not isinstance(roi, dict):
            fail(f"{label}: ROI {index} must be an object")
        roi_id = roi.get("id")
        if not isinstance(roi_id, str) or roi_id not in ROI_IDS:
            fail(f"{label}: ROI id must be eyes-lashes or skin")
        origin_x = require_int(roi.get("x"), f"{label} ROI x")
        origin_y = require_int(roi.get("y"), f"{label} ROI y")
        width = require_int(roi.get("width"), f"{label} ROI width")
        height = require_int(roi.get("height"), f"{label} ROI height")
        if origin_x < 0 or origin_y < 0 or width <= 0 or height <= 0:
            fail(f"{label}: ROI {roi_id} is empty or negative")
        if origin_x + width > out_w or origin_y + height > out_h:
            fail(f"{label}: ROI {roi_id} exceeds the expected output")
        seen.append(roi_id)
    if tuple(seen) != ROI_IDS:
        fail(f"{label}: ROIs must be eyes-lashes then skin")


def validate_case_structure(case: Any, index: int) -> dict[str, Any]:
    label = f"case[{index}]"
    if not isinstance(case, dict):
        fail(f"{label}: must be an object")
    missing = sorted(REQUIRED_CASE_KEYS.difference(case))
    if missing:
        fail(f"{label}: missing {', '.join(missing)}")
    case_id = case["case_id"]
    if not isinstance(case_id, str) or _CASE_ID.fullmatch(case_id) is None:
        fail(f"{label}: case_id must be hr-01..hr-06 or lr-01..lr-06")
    identity = case["identity_group"]
    if not isinstance(identity, str) or _IDENTITY.fullmatch(identity) is None:
        fail(f"{case_id}: identity_group is invalid")
    if case["split"] not in {"pilot", "validation"}:
        fail(f"{case_id}: split must be pilot or validation")
    if case["stratum"] not in {"reference", "native_lr"}:
        fail(f"{case_id}: stratum must be reference or native_lr")
    expected_stratum = "reference" if case_id.startswith("hr-") else "native_lr"
    if case["stratum"] != expected_stratum:
        fail(f"{case_id}: stratum does not match its case id")
    if case["source_path"] != f"{case_id}.jpg":
        fail(f"{case_id}: source_path must be {case_id}.jpg")
    if case["source_mode"] != "RGB":
        fail(f"{case_id}: source_mode must be RGB")
    require_sha256(case["source_sha256"], f"{case_id} source_sha256")
    source_w = require_int(case["source_width"], f"{case_id} source_width")
    source_h = require_int(case["source_height"], f"{case_id} source_height")
    if source_w <= 0 or source_h <= 0:
        fail(f"{case_id}: source dimensions must be positive")
    crop = case["crop_xywh"]
    if not isinstance(crop, list) or len(crop) != 4:
        fail(f"{case_id}: crop_xywh must be four integers")
    crop_ints = [require_int(value, f"{case_id} crop") for value in crop]
    expected = (
        require_int(case["expected_output_width"], f"{case_id} expected_output_width"),
        require_int(
            case["expected_output_height"],
            f"{case_id} expected_output_height",
        ),
    )
    if expected[0] <= 0 or expected[1] <= 0:
        fail(f"{case_id}: expected output must be positive")
    validate_geometry(
        case["stratum"],
        crop_ints,
        (source_w, source_h),
        expected,
        case_id,
    )
    validate_rois(case["rois"], expected, case_id)
    validate_provenance(case["provenance"], case_id)
    seed = require_int(case["seed"], f"{case_id} seed")
    if seed < 0 or seed > SEED_MAX:
        fail(f"{case_id}: seed must fit in 32 bits")
    return case


def check_cohort(cases: list[dict[str, Any]]) -> None:
    if len(cases) != CASE_COUNT:
        fail("the lock must contain 12 cases")
    splits: dict[str, list[str]] = {"reference": [], "native_lr": []}
    identities: list[str] = []
    case_ids: list[str] = []
    for case in cases:
        splits[case["stratum"]].append(case["split"])
        identities.append(case["identity_group"])
        case_ids.append(case["case_id"])
    expected_ids = {f"hr-{index:02d}" for index in range(1, 7)} | {
        f"lr-{index:02d}" for index in range(1, 7)
    }
    if set(case_ids) != expected_ids or len(case_ids) != CASE_COUNT:
        fail("case ids must be exactly hr-01..hr-06 and lr-01..lr-06")
    if len(set(identities)) != CASE_COUNT:
        fail("identity groups must be distinct")
    for stratum, seen in splits.items():
        if seen != EXPECTED_SPLITS:
            fail(f"{stratum}: expected two pilots then four validation cases in lock order")


def read_source_image(
    path: Path,
    expected_sha256: str,
    expected_size: tuple[int, int],
    label: str,
) -> bytes:
    if sha256_file(path) != expected_sha256:
        fail(f"{label}: source sha256 does not match the lock")
    raw = b""
    try:
        with Image.open(path) as image:
            image.load()
            # Stored pixels only: no EXIF orientation and no ICC transform.
            if bool(getattr(image, "is_animated", False)) or getattr(image, "n_frames", 1) != 1:
                fail(f"{label}: source has more than one frame")
            if image.mode != "RGB":
                fail(f"{label}: source mode is {image.mode}, the lock requires RGB")
            if image.size != expected_size:
                fail(
                    f"{label}: decoded size is {image.size[0]}x{image.size[1]}, "
                    f"the lock requires {expected_size[0]}x{expected_size[1]}"
                )
            raw = image.tobytes()
    except CorpusPreparationError:
        raise
    except (UnidentifiedImageError, OSError) as exc:
        raise CorpusPreparationError(f"{label}: source image cannot be decoded") from exc
    expected_len = expected_size[0] * expected_size[1] * 3
    if len(raw) != expected_len:
        fail(f"{label}: decoded image is not packed RGB8")
    if sha256_file(path) != expected_sha256:
        fail(f"{label}: source changed while it was read")
    return raw


def check_distinct_sources(plans: list[CasePlan]) -> None:
    paths = [plan.resolved_source for plan in plans]
    if len(set(paths)) != len(paths):
        fail("two cases resolve to the same source path")
    inodes: list[tuple[int, int]] = []
    for path in paths:
        info = path.stat()
        inodes.append((info.st_dev, info.st_ino))
    if len(set(inodes)) != len(inodes):
        fail("two cases resolve to the same source file")


@dataclass
class CasePlan:
    raw: dict[str, Any]
    resolved_source: Path
    crop: tuple[int, int, int, int]
    expected_output: tuple[int, int]


def bind_sources(root: Path, cases: list[dict[str, Any]]) -> list[CasePlan]:
    plans: list[CasePlan] = []
    for case in cases:
        case_id = case["case_id"]
        resolved = confine_source(root, case["source_path"], case_id)
        read_source_image(
            resolved,
            case["source_sha256"],
            (case["source_width"], case["source_height"]),
            case_id,
        )
        crop = case["crop_xywh"]
        plans.append(
            CasePlan(
                raw=case,
                resolved_source=resolved,
                crop=(crop[0], crop[1], crop[2], crop[3]),
                expected_output=(
                    case["expected_output_width"],
                    case["expected_output_height"],
                ),
            )
        )
    check_distinct_sources(plans)
    return plans


def validate_lock(lock: dict[str, Any], root: Path) -> list[CasePlan]:
    if lock.get("schema") != LOCK_SCHEMA:
        fail(f"lock schema must be {LOCK_SCHEMA}")
    if lock.get("id") != STUDY_ID:
        fail(f"lock id must be {STUDY_ID}")
    for field in LOCK_TEXT_FIELDS:
        require_text(lock.get(field), f"lock {field}")
    cases = lock.get("cases")
    if not isinstance(cases, list):
        fail("lock cases must be a list")
    structured = [validate_case_structure(case, index) for index, case in enumerate(cases)]
    check_cohort(structured)
    return bind_sources(root, structured)


def crop_rgb8(
    raw: bytes,
    size: tuple[int, int],
    crop: tuple[int, int, int, int],
) -> Image.Image:
    """Crop packed RGB8. The image carries no EXIF and no ICC profile."""
    width, height = size
    origin_x, origin_y, crop_w, crop_h = crop
    if (
        origin_x < 0
        or origin_y < 0
        or crop_w <= 0
        or crop_h <= 0
        or origin_x + crop_w > width
        or origin_y + crop_h > height
    ):
        fail("crop exceeds the source")
    image = Image.frombytes("RGB", size, raw)
    cropped = image.crop((origin_x, origin_y, origin_x + crop_w, origin_y + crop_h))
    packed = cropped.tobytes()
    if (
        cropped.mode != "RGB"
        or cropped.size != (crop_w, crop_h)
        or len(packed) != crop_w * crop_h * 3
    ):
        fail("crop did not produce the expected RGB8 frame")
    return Image.frombytes("RGB", (crop_w, crop_h), packed)


def write_png(image: Image.Image, path: Path) -> str:
    expected = image.tobytes()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as handle:
        image.save(
            handle,
            format="PNG",
            optimize=False,
            compress_level=PNG_COMPRESS_LEVEL,
        )
        handle.flush()
        os.fsync(handle.fileno())
    with Image.open(path) as reloaded:
        reloaded.load()
        if reloaded.mode != "RGB" or reloaded.size != image.size or reloaded.tobytes() != expected:
            fail(f"PNG round-trip changed pixels: {path.name}")
    return sha256_file(path)


def reference_input_from_crop(
    crop: Image.Image,
    resample: Any,
) -> tuple[Image.Image, str]:
    width, height = crop.size
    if width % OUTPUT_SCALE or height % OUTPUT_SCALE:
        fail("reference crop is not divisible by the output scale")
    half = (width // OUTPUT_SCALE, height // OUTPUT_SCALE)
    resized = crop.resize(half, resample)
    resized_raw = resized.tobytes()
    if len(resized_raw) != half[0] * half[1] * 3:
        fail("Lanczos resize did not produce packed RGB8")
    clean = Image.frombytes("RGB", half, resized_raw)
    buffer = io.BytesIO()
    clean.save(
        buffer,
        format="JPEG",
        quality=JPEG_QUALITY,
        subsampling=JPEG_SUBSAMPLING,
        optimize=False,
        progressive=False,
    )
    jpeg = buffer.getvalue()
    if len(jpeg) < 4 or not jpeg.startswith(b"\xff\xd8") or b"\xff\xd9" not in jpeg:
        fail("in-memory JPEG is incomplete")
    jpeg_sha = sha256_bytes(jpeg)
    try:
        with Image.open(io.BytesIO(jpeg)) as decoded:
            decoded.load()
            if decoded.mode != "RGB" or decoded.size != half:
                fail("decoded JPEG is not the expected RGB8 frame")
            decoded_raw = decoded.tobytes()
    except (UnidentifiedImageError, OSError) as exc:
        raise CorpusPreparationError("in-memory JPEG cannot be decoded") from exc
    if len(decoded_raw) != half[0] * half[1] * 3:
        fail("decoded JPEG is not packed RGB8")
    return Image.frombytes("RGB", half, decoded_raw), jpeg_sha


def copy_verified(source: Path, dest: Path, expected_sha256: str, label: str) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        with source.open("rb") as src, dest.open("wb") as dst:
            shutil.copyfileobj(src, dst, length=READ_CHUNK)
            dst.flush()
            os.fsync(dst.fileno())
    except OSError as exc:
        raise CorpusPreparationError(f"{label}: cannot copy source: {exc}") from exc
    if sha256_file(dest) != expected_sha256 or sha256_file(source) != expected_sha256:
        fail(f"{label}: copied source does not match the lock sha256")
    if dest.stat().st_size != source.stat().st_size:
        fail(f"{label}: copied source size changed")


def build_case(staging: Path, plan: CasePlan, resample: Any) -> dict[str, Any]:
    case = plan.raw
    case_id = case["case_id"]
    raw = read_source_image(
        plan.resolved_source,
        case["source_sha256"],
        (case["source_width"], case["source_height"]),
        case_id,
    )
    source_rel = f"sources/{case_id}.jpg"
    copy_verified(
        plan.resolved_source,
        staging / "sources" / f"{case_id}.jpg",
        case["source_sha256"],
        case_id,
    )
    cropped = crop_rgb8(raw, (case["source_width"], case["source_height"]), plan.crop)
    if case["stratum"] == "reference":
        reference_rel = f"reference/{case_id}.png"
        input_rel = f"input/{case_id}.png"
        reference_sha = write_png(cropped, staging / "reference" / f"{case_id}.png")
        degraded, jpeg_sha = reference_input_from_crop(cropped, resample)
        input_sha = write_png(degraded, staging / "input" / f"{case_id}.png")
        input_size = degraded.size
        reference_path: str | None = reference_rel
        reference_sha256: str | None = reference_sha
        reference_width: int | None = cropped.size[0]
        reference_height: int | None = cropped.size[1]
        transform: dict[str, Any] = {
            "kind": "reference_lanczos_jpeg",
            "recipe_id": RECIPE_ID,
            "resample": "lanczos",
            "scale": 0.5,
            "jpeg_quality": JPEG_QUALITY,
            "jpeg_subsampling": JPEG_SUBSAMPLING,
            "jpeg_sha256": jpeg_sha,
        }
    else:
        input_rel = f"input/{case_id}.png"
        input_sha = write_png(cropped, staging / "input" / f"{case_id}.png")
        input_size = cropped.size
        reference_path = None
        reference_sha256 = None
        reference_width = None
        reference_height = None
        transform = {"kind": "native_crop", "interpolation": False}
    if (
        input_size[0] * OUTPUT_SCALE != plan.expected_output[0]
        or input_size[1] * OUTPUT_SCALE != plan.expected_output[1]
    ):
        fail(f"{case_id}: input size is not exactly half the expected output")
    assert_relative_artifact(source_rel, case_id)
    assert_relative_artifact(input_rel, case_id)
    if reference_path is not None:
        assert_relative_artifact(reference_path, case_id)
    return {
        "case_id": case_id,
        "identity_group": case["identity_group"],
        "split": case["split"],
        "stratum": case["stratum"],
        "seed": case["seed"],
        "lock_source_path": case["source_path"],
        "source_path": source_rel,
        "source_sha256": case["source_sha256"],
        "source_width": case["source_width"],
        "source_height": case["source_height"],
        "source_mode": case["source_mode"],
        "crop_xywh": case["crop_xywh"],
        "provenance": case["provenance"],
        "input_path": input_rel,
        "input_sha256": input_sha,
        "input_width": input_size[0],
        "input_height": input_size[1],
        "reference_path": reference_path,
        "reference_sha256": reference_sha256,
        "reference_width": reference_width,
        "reference_height": reference_height,
        "geometry_output": {
            "width": plan.expected_output[0],
            "height": plan.expected_output[1],
            "scale": OUTPUT_SCALE,
        },
        "rois": case["rois"],
        "transform": transform,
    }


def counts_of(cases: list[dict[str, Any]]) -> dict[str, int]:
    return {
        "cases": len(cases),
        "reference": sum(case["stratum"] == "reference" for case in cases),
        "native_lr": sum(case["stratum"] == "native_lr" for case in cases),
        "pilot": sum(case["split"] == "pilot" for case in cases),
        "validation": sum(case["split"] == "validation" for case in cases),
    }


def study_document(
    lock: dict[str, Any],
    lock_sha256: str,
    script_sha256: str,
    created_at: str,
    cases: list[dict[str, Any]],
    resample: Any,
) -> dict[str, Any]:
    counts = counts_of(cases)
    if counts != EXPECTED_COUNTS:
        fail(f"cohort counts are {counts}")
    return {
        "schema": STUDY_SCHEMA,
        "id": lock["id"],
        "created_at": created_at,
        "lock_created_at": lock["created_at"],
        "protocol": lock["protocol"],
        "lock_source_root": lock["source_root"],
        "study_scope": lock["study_scope"],
        "selection": lock["selection"],
        "roi_basis": lock["roi_basis"],
        "lock_archive": "source-lock.json",
        "lock_sha256": lock_sha256,
        "generator": {
            "name": "prepare_public_corpus.py",
            "sha256": script_sha256,
            "python_version": platform.python_version(),
            "python_implementation": platform.python_implementation(),
            "pillow_version": PIL.__version__,
            "lanczos": {
                "name": "Image.Resampling.LANCZOS",
                "value": int(resample),
            },
            "png": {
                "optimize": False,
                "compress_level": PNG_COMPRESS_LEVEL,
            },
        },
        "transform": {
            "reference": {
                "crop": ("native RGB8; EXIF orientation not applied; ICC profile not applied"),
                "reference_encoding": "PNG",
                "degradation": (
                    "Lanczos resize to 1/2, then JPEG quality 75 "
                    "subsampling 2 in memory; input PNG is the decode "
                    "of that JPEG"
                ),
                "recipe_id": RECIPE_ID,
                "resample": "lanczos",
                "scale": 0.5,
                "jpeg_quality": JPEG_QUALITY,
                "jpeg_subsampling": JPEG_SUBSAMPLING,
                "jpeg_subsampling_chroma": "4:2:0",
                "jpeg_optimize": False,
                "jpeg_progressive": False,
                "input_encoding": "PNG",
            },
            "native_lr": {
                "crop": "native RGB8; no interpolation",
                "reference": None,
                "input_encoding": "PNG",
                "fidelity_scores": False,
            },
        },
        "distribution": {
            "pixel_export": False,
            "reader_packet": None,
            "fei": "local research only; redistribution prohibited",
        },
        "fidelity_scores": {
            "computed_by_preparation": False,
            "native_lr": False,
        },
        "counts": counts,
        "reference_manifest": "reference-corpus.json",
        "cases": cases,
    }


def reference_case(study_case: dict[str, Any]) -> dict[str, Any]:
    case_id = study_case["case_id"]
    if (
        not isinstance(study_case["reference_path"], str)
        or not isinstance(study_case["reference_sha256"], str)
        or not isinstance(study_case["reference_width"], int)
        or not isinstance(study_case["reference_height"], int)
    ):
        fail(f"{case_id}: reference artifact is incomplete")
    rois = []
    for roi in study_case["rois"]:
        rois.append(
            {
                "id": roi["id"],
                "label": ROI_LABELS[roi["id"]],
                "x": roi["x"],
                "y": roi["y"],
                "width": roi["width"],
                "height": roi["height"],
            }
        )
    origin_x, origin_y, width, height = study_case["crop_xywh"]
    return {
        "id": case_id,
        "family": "reference",
        "title": case_id,
        "description": (
            f"Official portrait {study_case['identity_group']}. "
            "Reference is the native RGB8 crop. Input is Lanczos ×0.5 "
            "then JPEG quality 75, 4:2:0, decoded to PNG. ROIs are in "
            "reference coordinates, equal to the expected ×2 output. "
            "The case seed comes from the source lock. The manifest "
            "seed 0 is unused."
        ),
        "seed": study_case["seed"],
        "reference_path": study_case["reference_path"],
        "input_path": study_case["input_path"],
        "reference_sha256": study_case["reference_sha256"],
        "input_sha256": study_case["input_sha256"],
        "reference_width": study_case["reference_width"],
        "reference_height": study_case["reference_height"],
        "input_width": study_case["input_width"],
        "input_height": study_case["input_height"],
        "expected_scale": 2.0,
        "recipe_id": RECIPE_ID,
        "degradation_steps": [
            {
                "operation": "crop_rgb8",
                "parameters": {
                    "x": origin_x,
                    "y": origin_y,
                    "width": width,
                    "height": height,
                    "exif_orientation": "not_applied",
                    "icc_profile": "not_applied",
                },
            },
            {
                "operation": "resize",
                "parameters": {
                    "width": width // OUTPUT_SCALE,
                    "height": height // OUTPUT_SCALE,
                    "scale_x": 0.5,
                    "scale_y": 0.5,
                    "resample": "lanczos",
                },
            },
            {
                "operation": "jpeg",
                "parameters": {
                    "quality": JPEG_QUALITY,
                    "subsampling": JPEG_SUBSAMPLING,
                    "subsampling_chroma": "4:2:0",
                    "optimize": False,
                    "progressive": False,
                    "in_memory": True,
                },
            },
            {
                "operation": "decode_to_png",
                "parameters": {"source": "in_memory_jpeg"},
            },
        ],
        "rois": rois,
        "tags": ["creative-detail", "reference", study_case["split"]],
        "technical_checks": list(TECHNICAL_CHECKS),
    }


def reference_manifest(
    study_cases: list[dict[str, Any]],
    created_at: str,
    script_sha256: str,
) -> dict[str, Any]:
    selected = [case for case in study_cases if case["stratum"] == "reference"]
    if any(case["stratum"] == "native_lr" for case in selected):
        fail("reference manifest must not include native LR cases")
    case_ids = [case["case_id"] for case in selected]
    expected_ids = {f"hr-{index:02d}" for index in range(1, 7)}
    if len(selected) != PER_STRATUM or set(case_ids) != expected_ids:
        fail("reference manifest requires hr-01..hr-06 only")
    if any(case_id.startswith("lr-") for case_id in case_ids):
        fail("reference manifest must not include lr cases")
    python_version = platform.python_version()
    pillow_version = PIL.__version__
    return {
        "schema_version": 1,
        "id": REFERENCE_MANIFEST_ID,
        "title": "Creative Detail public reference stratum",
        "created_at": created_at,
        "generator_version": (
            f"prepare_public_corpus.py@{script_sha256} "
            f"python/{python_version} pillow/{pillow_version}"
        ),
        "seed": MANIFEST_SEED,
        "cases_per_family": PER_STRATUM,
        "families": ["reference"],
        "cases": [reference_case(case) for case in selected],
    }


def assert_built(study: dict[str, Any]) -> None:
    assert_relative_artifact(study["lock_archive"], "lock_archive")
    assert_relative_artifact(study["reference_manifest"], "reference_manifest")
    for case in study["cases"]:
        case_id = case["case_id"]
        assert_relative_artifact(case["source_path"], case_id)
        assert_relative_artifact(case["input_path"], case_id)
        if case["stratum"] == "native_lr":
            if (
                case["reference_path"] is not None
                or case["reference_sha256"] is not None
                or case["reference_width"] is not None
                or case["reference_height"] is not None
            ):
                fail(f"{case_id}: native LR reference must be null")
            if case["transform"].get("kind") != "native_crop":
                fail(f"{case_id}: native LR transform must be a native crop")
            if "jpeg_sha256" in case["transform"] or "resample" in case["transform"]:
                fail(f"{case_id}: native LR transform must not record a degradation")
            continue
        assert_relative_artifact(case["reference_path"], case_id)
        require_sha256(case["reference_sha256"], f"{case_id} reference_sha256")
        require_sha256(case["transform"]["jpeg_sha256"], f"{case_id} jpeg_sha256")


def script_sha256() -> str:
    path = Path(__file__).resolve(strict=True)
    if not stat.S_ISREG(path.stat().st_mode):
        fail("prepare script is not a regular file")
    return sha256_file(path)


def remove_tree(path: Path) -> None:
    try:
        shutil.rmtree(path)
    except OSError as exc:
        print(
            f"error: could not remove staging directory {path}: {exc}",
            file=sys.stderr,
        )


def prepare(source_root: Path, lock_path: Path, output: Path) -> dict[str, Any]:
    destination = output_destination(output)
    resample = require_lanczos()
    lock_bytes, lock_sha, lock = load_lock(lock_path)
    root = resolve_directory(source_root)
    plans = validate_lock(lock, root)
    script_hash = script_sha256()
    if os.path.lexists(destination) or os.path.lexists(output):
        fail(f"output already exists: {output}")
    parent = destination.parent
    try:
        parent.mkdir(parents=True, exist_ok=True)
        parent_real = parent.resolve(strict=True)
    except OSError as exc:
        raise CorpusPreparationError(f"cannot create the output parent: {exc}") from exc
    final_dir = parent_real / destination.name
    if os.path.lexists(final_dir) or os.path.lexists(destination):
        fail(f"output already exists: {destination}")

    staging: Path | None = None
    claimed = False
    published = False
    created_at = ""
    try:
        try:
            staging = Path(
                tempfile.mkdtemp(
                    prefix=f".{final_dir.name}-staging-",
                    dir=parent_real,
                )
            )
        except OSError as exc:
            raise CorpusPreparationError(f"cannot create staging directory: {exc}") from exc
        created_at = datetime.now(UTC).isoformat(timespec="seconds")
        built = [build_case(staging, plan, resample) for plan in plans]
        study = study_document(
            lock,
            lock_sha,
            script_hash,
            created_at,
            built,
            resample,
        )
        reference_doc = reference_manifest(built, created_at, script_hash)
        assert_built(study)
        lock_archive = staging / "source-lock.json"
        write_bytes(lock_archive, lock_bytes)
        if sha256_file(lock_archive) != lock_sha:
            fail("archived lock does not match the lock bytes")
        write_json(staging / "reference-corpus.json", reference_doc)
        write_json(staging / "corpus.json", study)
        fsync_dir(staging)
        if os.path.lexists(final_dir):
            fail(f"output already exists: {final_dir}")
        try:
            os.mkdir(final_dir)
        except FileExistsError as exc:
            raise CorpusPreparationError(f"output already exists: {final_dir}") from exc
        claimed = True
        try:
            # Windows rename refuses even an empty destination directory.
            # Release our empty claim; Windows rename still refuses replacement.
            if os.name == "nt":
                os.rmdir(final_dir)
                claimed = False
            os.rename(staging, final_dir)
        except OSError as exc:
            raise CorpusPreparationError(f"cannot publish the corpus: {exc}") from exc
        published = True
    finally:
        if not published:
            if staging is not None and staging.exists():
                remove_tree(staging)
            if claimed:
                try:
                    os.rmdir(final_dir)
                except OSError as exc:
                    print(
                        f"error: could not remove unpublished output {final_dir}: {exc}",
                        file=sys.stderr,
                    )
    with contextlib.suppress(OSError):
        fsync_dir(parent_real)
    return {
        "cases": CASE_COUNT,
        "output": str(final_dir),
        "created_at": created_at,
        "lock_sha256": lock_sha,
        "script_sha256": script_hash,
    }


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Prepare the creative-detail public corpus offline. "
            "Reads a source lock and local images. Does not use the network."
        )
    )
    parser.add_argument("--source-root", required=True, type=Path)
    parser.add_argument("--lock", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        result = prepare(args.source_root, args.lock, args.output)
    except CorpusPreparationError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"prepared {result['cases']} cases")
    print(f"output: {result['output']}")
    print(f"created_at: {result['created_at']}")
    print(f"lock_sha256: {result['lock_sha256']}")
    print(f"script_sha256: {result['script_sha256']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
