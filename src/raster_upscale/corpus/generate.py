# ruff: noqa: E501
from __future__ import annotations

import shutil
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageCms, ImageDraw, ImageFilter, ImageFont

from raster_upscale import __version__
from raster_upscale.color.icc import freeze_icc_creation_datetime
from raster_upscale.corpus.degradations import apply_degradation
from raster_upscale.corpus.hybrid_rois import hybrid_rois_for_family
from raster_upscale.corpus.report import build_corpus_report
from raster_upscale.corpus.repository import save_corpus
from raster_upscale.corpus.schema import (
    CorpusCase,
    CorpusManifest,
    DegradationStep,
    RegionOfInterest,
)
from raster_upscale.image.io import inspect_image, sha256_file

CANVAS_SIZE = (640, 480)
DEFAULT_SCALE = 4.0
FAMILIES = (
    "clean-photo",
    "phone-jpeg",
    "portrait",
    "text-ui-document",
    "illustration",
    "archive-grain",
    "oversharpened",
    "ai-cgi",
)


def generate_smoke_corpus(
    output_directory: Path,
    *,
    seed: int = 20260802,
    cases_per_family: int = 4,
    include_technical: bool = True,
    overwrite: bool = False,
) -> tuple[CorpusManifest, Path]:
    if cases_per_family < 1:
        raise ValueError("cases_per_family must be positive")
    output_directory = output_directory.resolve()
    if output_directory.exists() and any(output_directory.iterdir()):
        if not overwrite:
            raise FileExistsError(
                f"Corpus directory is not empty: {output_directory}; use --overwrite"
            )
        shutil.rmtree(output_directory)
    output_directory.mkdir(parents=True, exist_ok=True)

    cases: list[CorpusCase] = []
    case_number = 0
    for family in FAMILIES:
        for variant in range(1, cases_per_family + 1):
            case_seed = seed + case_number * 1009
            case_number += 1
            reference = _render_case(family, variant, np.random.default_rng(case_seed))
            steps = _recipe_for(family, variant)
            degraded = apply_degradation(reference, steps, seed=case_seed + 17)
            case_id = f"{family}-{variant:02d}"
            cases.append(
                _save_case(
                    output_directory,
                    case_id=case_id,
                    family=family,
                    title=f"{_family_title(family)} · {variant}",
                    description=_family_description(family),
                    seed=case_seed,
                    reference=reference,
                    degraded=degraded,
                    steps=steps,
                    recipe_id=f"{family}-v{variant}",
                    tags=_family_tags(family),
                    technical_checks=[],
                )
            )
    if include_technical:
        cases.extend(_technical_cases(output_directory, seed + 900_000))

    families = [*FAMILIES]
    if include_technical:
        families.append("technical")
    manifest = CorpusManifest(
        id="smoke-v0-2",
        title="Raster_Upscale synthetic smoke corpus v0.2",
        created_at=datetime.now(UTC),
        generator_version=__version__,
        seed=seed,
        cases_per_family=cases_per_family,
        families=families,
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
    tags: list[str],
    technical_checks: list[str],
    input_suffix: str = ".png",
    input_save_kwargs: dict[str, object] | None = None,
) -> CorpusCase:
    reference_path = root / "references" / family / f"{case_id}.png"
    input_path = root / "inputs" / family / f"{case_id}{input_suffix}"
    reference_path.parent.mkdir(parents=True, exist_ok=True)
    input_path.parent.mkdir(parents=True, exist_ok=True)
    icc = _srgb_icc_profile()
    reference.save(reference_path, format="PNG", icc_profile=icc)
    kwargs: dict[str, object] = dict(input_save_kwargs or {})
    kwargs.setdefault("icc_profile", icc)
    image_format = "JPEG" if input_suffix.lower() in {".jpg", ".jpeg"} else "PNG"
    degraded.save(input_path, format=image_format, **kwargs)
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
        expected_scale=DEFAULT_SCALE,
        recipe_id=recipe_id,
        degradation_steps=steps,
        rois=[*_default_rois(), *hybrid_rois_for_family(family)],
        tags=tags,
        technical_checks=technical_checks,
    )


def _technical_cases(root: Path, seed: int) -> list[CorpusCase]:
    cases: list[CorpusCase] = []
    orientation_reference = _render_case("text-ui-document", 9, np.random.default_rng(seed))
    orientation_lr = orientation_reference.resize((160, 120), Image.Resampling.LANCZOS)
    stored_pixels = orientation_lr.rotate(90, expand=True)
    exif = Image.Exif()
    exif[274] = 6
    cases.append(
        _save_case(
            root,
            case_id="technical-orientation",
            family="technical",
            title="EXIF orientation sentinel",
            description="Stored pixels require EXIF orientation normalisation.",
            seed=seed,
            reference=orientation_reference,
            degraded=stored_pixels.convert("RGB"),
            steps=[
                DegradationStep(
                    operation="downsample",
                    parameters={"factor": 4, "resample": "lanczos"},
                ),
                DegradationStep(operation="exif_orientation", parameters={"orientation": 6}),
            ],
            recipe_id="technical-orientation-v1",
            tags=["exif", "orientation", "jpeg"],
            technical_checks=["orientation"],
            input_suffix=".jpg",
            input_save_kwargs={"quality": 92, "subsampling": 0, "exif": exif.tobytes()},
        )
    )

    alpha_reference = _alpha_reference()
    cases.append(
        _save_case(
            root,
            case_id="technical-alpha",
            family="technical",
            title="RGBA alpha sentinel",
            description="Translucent edges expose alpha-loss and fringe errors.",
            seed=seed + 1,
            reference=alpha_reference,
            degraded=alpha_reference.resize((160, 120), Image.Resampling.LANCZOS),
            steps=[_downsample_step("lanczos")],
            recipe_id="technical-alpha-v1",
            tags=["alpha", "rgba"],
            technical_checks=["alpha"],
        )
    )

    icc_reference = _render_case("clean-photo", 8, np.random.default_rng(seed + 2))
    cases.append(
        _save_case(
            root,
            case_id="technical-icc",
            family="technical",
            title="Embedded ICC sentinel",
            description="The embedded sRGB profile must survive the pipeline.",
            seed=seed + 2,
            reference=icc_reference,
            degraded=icc_reference.resize((160, 120), Image.Resampling.LANCZOS),
            steps=[_downsample_step("lanczos")],
            recipe_id="technical-icc-v1",
            tags=["icc", "colour-management"],
            technical_checks=["icc-profile"],
        )
    )

    seam_reference = _seam_reference()
    cases.append(
        _save_case(
            root,
            case_id="technical-seams",
            family="technical",
            title="Tile seam sentinel",
            description="Continuous grids and diagonals expose tile discontinuities.",
            seed=seed + 3,
            reference=seam_reference,
            degraded=seam_reference.resize((160, 120), Image.Resampling.BOX),
            steps=[_downsample_step("box")],
            recipe_id="technical-seams-v1",
            tags=["tiling", "seams"],
            technical_checks=["tile-seams"],
        )
    )
    return cases


def _render_case(family: str, variant: int, rng: np.random.Generator) -> Image.Image:
    if family == "ai-cgi":
        return _render_cgi(variant, rng)
    palettes = {
        "clean-photo": ((205, 222, 230), (244, 224, 196)),
        "phone-jpeg": ((31, 39, 54), (177, 118, 84)),
        "portrait": ((190, 199, 211), (126, 135, 144)),
        "text-ui-document": ((243, 243, 239), (232, 233, 229)),
        "illustration": ((236, 225, 202), (236, 225, 202)),
        "archive-grain": ((218, 202, 166), (151, 125, 92)),
        "oversharpened": ((225, 226, 222), (225, 226, 222)),
    }
    image = _gradient(*palettes[family])
    draw = ImageDraw.Draw(image, "RGBA")
    if family == "clean-photo":
        _draw_clean(draw, variant, rng)
    elif family == "phone-jpeg":
        _draw_phone(draw, variant, rng)
    elif family == "portrait":
        _draw_portrait(draw, variant, rng)
    elif family == "text-ui-document":
        _draw_document(draw, variant)
    elif family == "illustration":
        _draw_illustration(draw, variant, rng)
    elif family == "archive-grain":
        _draw_archive(draw, variant, rng)
        image = image.filter(ImageFilter.GaussianBlur(0.35))
    else:
        _draw_oversharpened(draw, variant, rng)
    return image


def _draw_clean(draw: ImageDraw.ImageDraw, variant: int, rng: np.random.Generator) -> None:
    horizon = 285 + (variant % 3) * 8
    draw.rectangle((0, horizon, 640, 480), fill=(112, 89, 68, 255))
    draw.ellipse((82, 144, 276, 338), fill=(238, 232, 216, 255), outline=(80, 74, 67), width=3)
    draw.ellipse((118, 176, 245, 303), fill=(180, 60 + variant * 8, 52, 255))
    draw.rectangle((370, 174, 492, 352), fill=(53, 91, 76, 255), outline=(25, 48, 41), width=3)
    for _ in range(34):
        x, y = int(rng.integers(325, 540)), int(rng.integers(70, 210))
        radius = int(rng.integers(5, 16))
        draw.line((430, 190, x, y), fill=(36, 78, 48, 150), width=2)
        draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=(42, 120, 63, 220))


def _draw_phone(draw: ImageDraw.ImageDraw, variant: int, rng: np.random.Generator) -> None:
    draw.rectangle((0, 300, 640, 480), fill=(42, 42, 44, 255))
    x = -20
    for index, width in enumerate((80, 112, 74, 138, 96, 120)):
        height = 130 + ((index + variant) % 4) * 45
        draw.rectangle((x, 300 - height, x + width, 330), fill=(50 + index * 11, 55, 67, 255))
        for wy in range(188 - height, 278, 24):
            for wx in range(x + 12, x + width - 8, 22):
                if rng.random() > 0.35:
                    draw.rectangle((wx, wy, wx + 8, wy + 12), fill=(232, 191, 105, 190))
        x += width - 4
    draw.rounded_rectangle((430, 76, 591, 125), radius=8, fill=(238, 219, 191, 230))
    draw.text((448, 88), f"RUE {variant}", font=_font(24), fill=(24, 30, 36, 255))


def _draw_portrait(draw: ImageDraw.ImageDraw, variant: int, rng: np.random.Generator) -> None:
    centers = [(320, 246)] if variant != 4 else [(230, 248), (410, 240)]
    for face_index, (cx, cy) in enumerate(centers):
        skin = (204 - face_index * 18, 155 - face_index * 12, 125, 255)
        draw.ellipse((cx - 118, cy - 168, cx + 118, cy + 162), fill=skin)
        draw.pieslice((cx - 132, cy - 184, cx + 132, cy + 34), 180, 360, fill=(48, 36, 32, 255))
        for eye_x in (cx - 44, cx + 44):
            draw.ellipse((eye_x - 25, cy - 45, eye_x + 25, cy - 10), fill=(242, 238, 225, 255))
            draw.ellipse((eye_x - 9, cy - 39, eye_x + 9, cy - 18), fill=(62, 80, 70, 255))
        draw.arc((cx - 52, cy + 42, cx + 52, cy + 105), 10, 170, fill=(125, 51, 54), width=5)
        for _ in range(50):
            px, py = int(rng.normal(cx, 60)), int(rng.normal(cy, 78))
            draw.point((px, py), fill=(115, 72, 58, 40))
    draw.rectangle((0, 410, 640, 480), fill=(47, 58, 73, 255))


def _draw_document(draw: ImageDraw.ImageDraw, variant: int) -> None:
    draw.rectangle((0, 0, 640, 58), fill=(31, 33, 37, 255))
    draw.text((24, 18), f"UPSCALE / CASE {variant:02d}", font=_font(20), fill=(245, 245, 242, 255))
    draw.rounded_rectangle((24, 84, 404, 444), radius=14, fill=(255, 255, 252, 255), outline=(208, 209, 204), width=2)
    draw.text((48, 108), "Fidelity report", font=_font(30), fill=(27, 29, 33, 255))
    lines = ("ABCDEF 0123456789", "Il1 O0 rn m 8B", "Scale x4 / seed 42", "No invented glyphs")
    for index, line in enumerate(lines):
        draw.text((48, 190 + index * 42), line, font=_font(18), fill=(27, 29, 33, 255))
    for row in range(12):
        for col in range(12):
            if (row * 7 + col * 11 + variant) % 5 < 2:
                x, y = 452 + col * 11, 106 + row * 11
                draw.rectangle((x, y, x + 8, y + 8), fill=(27, 29, 33, 255))


def _draw_illustration(draw: ImageDraw.ImageDraw, variant: int, rng: np.random.Generator) -> None:
    draw.ellipse((102, 70, 538, 430), fill=(201, 89, 73, 255), outline=(34, 34, 31), width=8)
    draw.polygon([(140, 376), (318, 102), (504, 380)], fill=(235, 206, 117, 255), outline=(34, 34, 31))
    draw.arc((196, 150, 448, 356), 20, 340, fill=(34, 34, 31), width=9)
    for x in range(126, 520, 13):
        for y in range(92, 422, 13):
            if ((x + y + variant * 7) // 13) % 3 == 0 and rng.random() > 0.2:
                draw.ellipse((x, y, x + 3, y + 3), fill=(35, 35, 32, 100))


def _draw_archive(draw: ImageDraw.ImageDraw, variant: int, rng: np.random.Generator) -> None:
    draw.rectangle((46, 38, 594, 442), outline=(76, 57, 39, 230), width=8)
    draw.ellipse((178, 86, 462, 386), fill=(105, 89, 72, 210))
    draw.ellipse((244, 102, 396, 264), fill=(173, 142, 111, 255))
    draw.rectangle((220, 244, 420, 410), fill=(83, 74, 65, 240))
    draw.text((72, 58), f"ARCHIVE {1910 + variant * 7}", font=_font(20), fill=(63, 48, 34, 230))
    for _ in range(700):
        x, y = int(rng.integers(0, 640)), int(rng.integers(0, 480))
        shade = int(rng.integers(35, 220))
        draw.point((x, y), fill=(shade, max(0, shade - 10), max(0, shade - 25), 55))


def _draw_oversharpened(draw: ImageDraw.ImageDraw, variant: int, rng: np.random.Generator) -> None:
    for y in range(0, 480, 24):
        for x in range(0, 640, 24):
            value = 38 if (x // 24 + y // 24) % 2 else 218
            draw.rectangle((x, y, x + 23, y + 23), fill=(value, value, value, 255))
    draw.ellipse((115, 66, 525, 412), fill=(172, 68, 62, 255), outline=(15, 15, 15), width=4)
    draw.rectangle((218, 146, 422, 332), fill=(235, 226, 199, 255), outline=(15, 15, 15), width=4)
    draw.text((246, 218), f"EDGE {variant}", font=_font(25), fill=(20, 20, 20, 255))
    for _ in range(32):
        x, y = int(rng.integers(230, 410)), int(rng.integers(158, 320))
        draw.line((x, y, x + int(rng.integers(-18, 19)), y + int(rng.integers(-18, 19))), fill=(30, 30, 30), width=2)


def _render_cgi(variant: int, rng: np.random.Generator) -> Image.Image:
    width, height = CANVAS_SIZE
    yy, xx = np.mgrid[0:height, 0:width]
    background = np.zeros((height, width, 3), dtype=np.float32)
    background[..., 0] = 28 + yy * 0.06
    background[..., 1] = 32 + yy * 0.08
    background[..., 2] = 42 + yy * 0.12
    dx, dy = (xx - 320) / 150, (yy - 220) / 150
    inside = dx * dx + dy * dy <= 1
    z = np.sqrt(np.clip(1 - dx * dx - dy * dy, 0, 1))
    light = np.clip(-0.45 * dx - 0.65 * dy + 0.8 * z, 0, 1)
    base = np.array([66 + variant * 10, 113, 190 - variant * 8], dtype=np.float32)
    for channel in range(3):
        sphere = base[channel] * (0.28 + 0.85 * light)
        background[..., channel] = np.where(inside, sphere, background[..., channel])
    background += rng.normal(0, 2.2, size=(height, width, 1))
    image = Image.fromarray(np.clip(background, 0, 255).astype(np.uint8), mode="RGB")
    draw = ImageDraw.Draw(image, "RGBA")
    draw.ellipse((170, 70, 470, 370), outline=(235, 241, 255, 150), width=2)
    for y in range(360, 481, 24):
        draw.line((0, y, 640, y), fill=(140, 166, 195, 90), width=1)
    draw.text((62, 56), f"RENDER {variant:02d}", font=_font(20), fill=(226, 236, 247, 255))
    return image


def _alpha_reference() -> Image.Image:
    image = Image.new("RGBA", CANVAS_SIZE, (0, 0, 0, 0))
    draw = ImageDraw.Draw(image, "RGBA")
    draw.ellipse((84, 52, 400, 368), fill=(190, 48, 67, 190), outline=(120, 20, 35, 255), width=7)
    draw.rounded_rectangle((266, 150, 566, 424), radius=58, fill=(44, 104, 164, 135), outline=(25, 64, 109, 245), width=6)
    draw.line((60, 420, 580, 60), fill=(25, 25, 25, 90), width=18)
    return image


def _seam_reference() -> Image.Image:
    image = Image.new("RGB", CANVAS_SIZE, (238, 238, 234))
    draw = ImageDraw.Draw(image)
    for x in range(0, 641, 16):
        draw.line((x, 0, x, 480), fill=(45, 45, 43), width=1)
    for y in range(0, 481, 16):
        draw.line((0, y, 640, y), fill=(45, 45, 43), width=1)
    for offset in range(-480, 640, 32):
        draw.line((offset, 0, offset + 480, 480), fill=(178, 53, 64), width=3)
    draw.ellipse((118, 38, 522, 442), outline=(38, 81, 126), width=7)
    return image


def _recipe_for(family: str, variant: int) -> list[DegradationStep]:
    blur = 0.3 + variant * 0.1
    quality = 94 - variant * 4
    if family == "phone-jpeg":
        return [
            DegradationStep(operation="gaussian_blur", parameters={"radius": 0.8 + variant * 0.18}),
            _downsample_step("bicubic"),
            DegradationStep(operation="chromatic_aberration", parameters={"pixels": 1 + variant // 3}),
            DegradationStep(operation="gaussian_noise", parameters={"sigma": 3.5 + variant * 1.3}),
            DegradationStep(operation="jpeg_roundtrip", parameters={"quality": 56 - variant * 6, "subsampling": 2}),
        ]
    if family == "portrait":
        return [
            DegradationStep(operation="gaussian_blur", parameters={"radius": 0.55 + variant * 0.1}),
            _downsample_step("lanczos"),
            DegradationStep(operation="gaussian_noise", parameters={"sigma": 1.5 + variant * 0.5, "monochrome": True}),
            DegradationStep(operation="jpeg_roundtrip", parameters={"quality": 82 - variant * 3, "subsampling": 1}),
        ]
    if family == "illustration":
        return [
            _downsample_step("lanczos"),
            DegradationStep(operation="posterize", parameters={"bits": 7 if variant < 3 else 6}),
            DegradationStep(operation="jpeg_roundtrip", parameters={"quality": quality, "subsampling": 1}),
        ]
    if family == "archive-grain":
        return [
            DegradationStep(operation="gaussian_blur", parameters={"radius": 0.65 + variant * 0.12}),
            _downsample_step("bicubic"),
            DegradationStep(operation="gaussian_noise", parameters={"sigma": 4.0 + variant, "monochrome": True}),
            DegradationStep(operation="jpeg_roundtrip", parameters={"quality": 66 - variant * 4, "subsampling": 1}),
        ]
    if family == "oversharpened":
        return [
            _downsample_step("bicubic"),
            DegradationStep(operation="resize_cycle", parameters={"factor": 0.62 + variant * 0.04, "down": "bilinear", "up": "bicubic"}),
            DegradationStep(operation="unsharp_mask", parameters={"radius": 1.2, "percent": 210 + variant * 20, "threshold": 0}),
            DegradationStep(operation="jpeg_roundtrip", parameters={"quality": 58 - variant * 5, "subsampling": 2}),
        ]
    return [
        DegradationStep(operation="gaussian_blur", parameters={"radius": blur}),
        _downsample_step("lanczos"),
        DegradationStep(operation="jpeg_roundtrip", parameters={"quality": quality, "subsampling": 0}),
    ]


def _downsample_step(resample: str) -> DegradationStep:
    return DegradationStep(
        operation="downsample",
        parameters={"factor": 4, "resample": resample},
    )


def _default_rois() -> list[RegionOfInterest]:
    return [
        RegionOfInterest(id="detail-a", label="Upper-left", x=48, y=48, width=192, height=144),
        RegionOfInterest(id="detail-b", label="Centre", x=224, y=144, width=192, height=192),
        RegionOfInterest(id="detail-c", label="Lower-right", x=400, y=288, width=192, height=144),
    ]


def _gradient(top: tuple[int, int, int], bottom: tuple[int, int, int]) -> Image.Image:
    height, width = CANVAS_SIZE[1], CANVAS_SIZE[0]
    y = np.linspace(0, 1, height, dtype=np.float32)[:, None, None]
    top_array = np.asarray(top, dtype=np.float32)[None, None, :]
    bottom_array = np.asarray(bottom, dtype=np.float32)[None, None, :]
    array = np.repeat(top_array * (1 - y) + bottom_array * y, width, axis=1)
    return Image.fromarray(np.clip(array, 0, 255).astype(np.uint8), mode="RGB")


def _font(size: int) -> ImageFont.ImageFont:
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


@lru_cache(maxsize=1)
def _srgb_icc_profile() -> bytes:
    return freeze_icc_creation_datetime(
        ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    )


def _family_title(family: str) -> str:
    return {
        "clean-photo": "Clean photographic detail",
        "phone-jpeg": "Phone image with JPEG damage",
        "portrait": "Portrait identity and skin detail",
        "text-ui-document": "Text, UI and glyph fidelity",
        "illustration": "Illustration and line-art edges",
        "archive-grain": "Archive scan and film grain",
        "oversharpened": "Previously upscaled and oversharpened",
        "ai-cgi": "AI/CGI texture and geometric edges",
    }[family]


def _family_description(family: str) -> str:
    return {
        "clean-photo": "Avoid inventing texture in a clean source.",
        "phone-jpeg": "Handle blur, noise, chroma damage and JPEG compression.",
        "portrait": "Preserve facial geometry and identity-sensitive features.",
        "text-ui-document": "Preserve exact glyphs, small text and interface lines.",
        "illustration": "Preserve flat colour, line continuity and halftone.",
        "archive-grain": "Separate structural detail from grain and scratches.",
        "oversharpened": "Avoid amplifying resize halos and compression damage.",
        "ai-cgi": "Preserve smooth shading, procedural texture and geometry.",
    }[family]


def _family_tags(family: str) -> list[str]:
    return {
        "clean-photo": ["photo", "high-fidelity"],
        "phone-jpeg": ["phone", "jpeg", "noise", "blur"],
        "portrait": ["face", "identity", "skin"],
        "text-ui-document": ["text", "ocr", "ui", "document"],
        "illustration": ["illustration", "line-art", "halftone"],
        "archive-grain": ["archive", "grain", "scan"],
        "oversharpened": ["oversharpen", "recompression", "ringing"],
        "ai-cgi": ["ai-image", "cgi", "procedural"],
    }[family]
