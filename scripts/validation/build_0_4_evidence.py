from __future__ import annotations

import argparse
import html
import json
import shutil
from pathlib import Path

from PIL import Image, ImageDraw

from raster_upscale.metrics.seams import compute_seam_metrics


def _reference_image() -> Image.Image:
    image = Image.new("RGB", (640, 480), (232, 233, 229))
    draw = ImageDraw.Draw(image)
    for x in range(0, image.width, 20):
        draw.line((x, 0, x, image.height), fill=(140, 143, 145), width=1)
    for y in range(0, image.height, 20):
        draw.line((0, y, image.width, y), fill=(140, 143, 145), width=1)
    for offset in range(-480, 640, 48):
        draw.line((offset, 0, offset + 480, 480), fill=(42, 48, 54), width=2)
    draw.rectangle((72, 82, 568, 398), outline=(20, 22, 24), width=3)
    draw.text((92, 102), "DECLARED BOUNDARY x=320", fill=(20, 22, 24))
    return image


def build(destination: Path) -> Path:
    destination = destination.resolve()
    if destination.exists():
        shutil.rmtree(destination)
    destination.mkdir(parents=True)

    reference = _reference_image()
    source = reference.resize((160, 120), Image.Resampling.BOX)
    clean = reference.copy()
    injected = reference.copy()
    pixels = injected.load()
    for y in range(injected.height):
        for x in range(320, injected.width):
            r, g, b = pixels[x, y]
            pixels[x, y] = (min(255, r + 18), min(255, g + 18), min(255, b + 18))

    paths = {
        "reference": destination / "reference.png",
        "source": destination / "source.png",
        "clean": destination / "clean-output.png",
        "injected": destination / "injected-step-output.png",
    }
    reference.save(paths["reference"])
    source.save(paths["source"])
    clean.save(paths["clean"])
    injected.save(paths["injected"])

    clean_metrics, clean_preview = compute_seam_metrics(
        paths["clean"],
        vertical_boundaries=[320],
        reference_path=paths["reference"],
        preview_path=destination / "clean-seam-analysis.png",
    )
    injected_metrics, injected_preview = compute_seam_metrics(
        paths["injected"],
        vertical_boundaries=[320],
        reference_path=paths["reference"],
        preview_path=destination / "injected-seam-analysis.png",
    )
    payload = {
        "schema_version": 1,
        "purpose": "Synthetic release evidence for residual declared-boundary diagnostics",
        "boundary_x": 320,
        "clean": clean_metrics,
        "injected_step": injected_metrics,
        "assertions": {
            "clean_mean_excess_below_one": clean_metrics[
                "seam_max_boundary_mean_excess_luma"
            ]
            < 1.0,
            "injected_mean_excess_above_ten": injected_metrics[
                "seam_max_boundary_mean_excess_luma"
            ]
            > 10.0,
            "injected_exceeds_clean": injected_metrics[
                "seam_max_boundary_mean_excess_luma"
            ]
            > clean_metrics["seam_max_boundary_mean_excess_luma"],
        },
    }
    (destination / "metrics.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    if not all(payload["assertions"].values()):
        raise RuntimeError(f"Release seam assertions failed: {payload['assertions']}")

    clean_value = clean_metrics["seam_max_boundary_mean_excess_luma"]
    injected_value = injected_metrics["seam_max_boundary_mean_excess_luma"]
    document = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Upscale Lab 0.4 seam validation</title>
<style>body{{font:15px/1.5 system-ui;margin:32px;max-width:1200px;background:#111318;color:#f3f4f6}}p{{color:#aeb6c2}}.grid{{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:18px}}figure{{margin:0;padding:14px;border:1px solid #303640;border-radius:10px;background:#191d23}}img{{width:100%;height:auto;display:block;background:#0b0d10}}figcaption{{margin-top:8px;color:#aeb6c2}}code{{color:#f0c66b}}@media(max-width:760px){{.grid{{grid-template-columns:1fr}}}}</style></head><body>
<h1>Residual seam diagnostic · controlled evidence</h1>
<p>A legitimate reference edge crosses the declared boundary at x=320 in both outputs. The second output additionally contains an artificial +18 RGB step on the right half.</p>
<p>Clean maximum mean excess: <code>{html.escape(str(clean_value))}</code>. Injected-step maximum mean excess: <code>{html.escape(str(injected_value))}</code>.</p>
<div class="grid">
<figure><img src="{clean_preview.name}" alt="Clean output seam analysis"><figcaption>Clean output: reference structure cancels in the residual.</figcaption></figure>
<figure><img src="{injected_preview.name}" alt="Injected seam analysis"><figcaption>Injected brightness step: the declared boundary is detected.</figcaption></figure>
<figure><img src="clean-output.png" alt="Clean output"><figcaption>Clean output</figcaption></figure>
<figure><img src="injected-step-output.png" alt="Output with injected step"><figcaption>Output with artificial +18 step</figcaption></figure>
</div></body></html>"""
    index = destination / "index.html"
    index.write_text(document, encoding="utf-8")
    return index


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("validation/seam-0.4"))
    args = parser.parse_args()
    print(build(args.output))


if __name__ == "__main__":
    main()
