"""Build local-only masked pilot readers from completed, hash-checked Lab runs."""

from __future__ import annotations

import argparse
import json
import random
import uuid
from pathlib import Path
from typing import Any

from jinja2 import Environment
from PIL import Image

from raster_upscale.evaluation.builder import _copy_artifact, _validate_case_alignment
from raster_upscale.runs.schema import RunRecord
from raster_upscale.storage import write_json_atomic
from scripts.creative_detail.plan_campaign import PILOTS, sha256_file
from scripts.creative_detail.run_pilots import checked_path, validated_plan

# A priori pilot comparisons; no output quality is used to select a pair.
COMPARISONS = (
    ("C020", "A"),
    ("C035", "A"),
    ("B", "A"),
    ("C020", "D020"),
    ("C035", "D035"),
    ("C020", "E"),
    ("C035", "E"),
    ("C020", "C035"),
)


def load_runs(
    campaign: Path, corpus: Path
) -> tuple[dict[str, Any], dict[tuple[str, str], tuple[Path, RunRecord]]]:
    plan = validated_plan(campaign / "plan.json", corpus)
    execution = json.loads((campaign / "execution.json").read_text())
    if execution["status"] != "succeeded" or execution["plan_sha256"] != sha256_file(
        campaign / "plan.json"
    ):
        raise ValueError("campaign not complete or plan changed")
    rows = {row["run_id"]: row for arm in plan["arms"] for row in arm["runs"]}
    items = execution["runs"]
    if len(items) != 28 or {row["run_id"] for row in items} != set(rows):
        raise ValueError("campaign must contain all 28 pilot runs exactly once")
    loaded: dict[tuple[str, str], tuple[Path, RunRecord]] = {}
    for item in items:
        row = rows[item["run_id"]]
        directory = Path(item["run_directory"]).resolve(strict=True)
        if not directory.is_relative_to(campaign.resolve()) or item["status"] != "succeeded":
            raise ValueError("run outside campaign or failed")
        if sha256_file(directory / "run.json") != item["run_sha256"]:
            raise ValueError("run record changed")
        record = RunRecord.model_validate_json((directory / "run.json").read_text())
        if record.input is None:
            raise ValueError("run source metadata missing")
        assets = record.provenance.assets
        if not assets or any(not asset.verified for asset in assets):
            raise ValueError("unverified model assets")
        required = (
            {"seedvr2-transformer", "seedvr2-vae"}
            if row["arm_id"] == "A"
            else {
                "unet-diffusion-pytorch-model-safetensors",
                "vae-diffusion-pytorch-model-safetensors",
            }
        )
        if row["arm_id"] not in ("A", "B"):
            required.add("sesqui-upscaler-sdxl")
        if not required.issubset({asset.id for asset in assets}):
            raise ValueError("required model fingerprints missing")
        for asset in assets:
            if asset.id == "implementation-code":
                continue
            revision = row["model_revision"]
            if isinstance(revision, dict):
                revision = revision["sesqui" if asset.id.startswith("sesqui-") else "sdxl"]
            if asset.revision != revision:
                raise ValueError("model revision differs from the pilot plan")
        if (
            str(record.status) != "succeeded"
            or record.request.model_id != row["model"]
            or record.request.seed != row["seed"]
            or record.context.get("case_id") != row["case_id"]
            or any(record.request.parameters.get(k) != v for k, v in row["params"].items())
            or record.input["normalized"]["sha256"] != row["input_sha256"]
            or (record.reference is not None) != (row["reference_path"] is not None)
        ):
            raise ValueError("run differs from its frozen pilot row")
        assert record.output is not None
        for artifact, metadata in (
            ("input_normalized", record.input["normalized"]),
            ("output", record.output),
        ):
            path = checked_path(directory, record.artifacts[artifact], metadata["sha256"])
            with Image.open(path) as image:
                if image.mode != "RGB" or image.size != (metadata["width"], metadata["height"]):
                    raise ValueError("run pixel geometry/format mismatch")
        if (record.output["width"], record.output["height"]) != (
            row["geometry"]["output_width"],
            row["geometry"]["output_height"],
        ):
            raise ValueError("output not exactly 2x")
        if row["arm_id"] not in ("A", "B"):
            metrics = record.adapter_metrics
            expected = 0 if row["arm_id"] == "E" else 10 if row["arm_id"].endswith("035") else 6
            if metrics["effective_steps"] != expected or metrics["noise_additions"] != bool(
                expected
            ):
                raise ValueError("unexpected denoising contract")
        loaded[(row["arm_id"], row["case_id"])] = (directory, record)
    for case in PILOTS:
        _validate_case_alignment(case, [loaded[(arm["arm_id"], case)] for arm in plan["arms"]])
        noise = {
            loaded[(arm, case)][1].adapter_metrics["noise_sha256"]
            for arm in ("C020", "C035", "D020", "D035")
        }
        if len(noise) != 1:
            raise ValueError("C/D did not receive identical initial noise")
    worker_hashes = set()
    for (arm, _), (_, record) in loaded.items():
        if arm in ("A", "B"):
            continue
        assets = record.adapter_metrics["worker_ready_metrics"]["runtime_provenance"]["assets"]
        hashes = [asset["sha256"] for asset in assets if asset["id"] == "lab-worker-code"]
        if len(hashes) != 1:
            raise ValueError("creative worker fingerprint missing")
        worker_hashes.update(hashes)
    if len(worker_hashes) != 1:
        raise ValueError("creative worker changed during the pilot")
    return plan, loaded


def assignments(seed: int) -> list[tuple[str, str, str]]:
    rng = random.Random(seed)
    result = []
    for a, b in COMPARISONS:
        for stratum in (PILOTS[:2], PILOTS[2:]):
            flip = rng.choice((False, True))
            for index, case in enumerate(stratum):
                left, right = (b, a) if flip ^ bool(index) else (a, b)
                result.append((case, left, right))
    rng.shuffle(result)
    return result


def build_readers(campaign: Path, corpus: Path, destination: Path, seed: int) -> None:
    plan, runs = load_runs(campaign, corpus)
    template = Environment(autoescape=True).from_string(
        Path(__file__).with_name("reader.html.j2").read_text()
    )
    destination.mkdir(parents=True, exist_ok=False)
    private = destination / "operator-only"
    private.mkdir()
    rois = {row["case_id"]: row["rois"] for row in plan["arms"][0]["runs"]}
    evaluation_id = uuid.uuid4().hex
    order = assignments(seed)
    answer_key: dict[str, Any] = {
        "evaluation_id": evaluation_id,
        "presentation_seed": seed,
        "readers": {},
    }
    for number in (1, 2):
        slot = f"reader-{number}"
        root = destination / slot
        root.mkdir()
        study: dict[str, Any] = {
            "schema": "creative-detail-reader-v1",
            "evaluation_id": evaluation_id,
            "reader_slot": slot,
            "items": [],
        }
        key = {}
        reader_order = list(order)
        if number == 2:
            random.Random(seed + 1).shuffle(reader_order)
        for case, first, second in reader_order:
            left, right = (first, second) if number == 1 else (second, first)
            pair_id = uuid.uuid4().hex[:16]
            folder = root / "assets" / pair_id
            folder.mkdir(parents=True)
            item: dict[str, Any] = {"pair_id": pair_id, "case_id": case, "rois": []}
            for label, arm, artifact in (
                ("source", left, "input_normalized"),
                ("left", left, "output"),
                ("right", right, "output"),
            ):
                directory, record = runs[(arm, case)]
                asset = _copy_artifact(directory, record, artifact, folder / f"{label}.png")
                item[label] = asset.path
            for roi in rois[case]:
                cropped = {"id": roi["id"]}
                for label in ("source", "left", "right"):
                    x, y, width, height = (roi[name] for name in ("x", "y", "width", "height"))
                    # Source ROI is the encompassing original pixel crop; never interpolate it.
                    box = (
                        (x // 2, y // 2, (x + width + 1) // 2, (y + height + 1) // 2)
                        if label == "source"
                        else (x, y, x + width, y + height)
                    )
                    path = folder / f"{roi['id']}-{label}.png"
                    with Image.open(root / item[label]) as image:
                        image.crop(box).save(path)
                    cropped[label] = path.relative_to(root).as_posix()
                item["rois"].append(cropped)
            study["items"].append(item)
            key[pair_id] = {"case_id": case, "left": left, "right": right}
        answer_key["readers"][slot] = key
        write_json_atomic(root / "study.json", study)
        # Safe only after escaping script terminators; no untrusted HTML is interpolated.
        from markupsafe import Markup

        payload = Markup(json.dumps(study, ensure_ascii=False).replace("</", "<\\/"))
        (root / "index.html").write_text(template.render(study_json=payload), encoding="utf-8")
        (root / "README.txt").write_text(
            "Lecture individuelle locale uniquement. Ne pas redistribuer ces images.\n"
            "Ouvrir index.html. Exporter puis transmettre seulement le JSON des votes à l'opérateur.\n"
            "Les références HR et la clé des modèles sont absentes de ce dossier.\n",
            encoding="utf-8",
        )
        # The operator retains hashes outside the reader surface, alongside the private key.
        write_json_atomic(
            private / f"{slot}-integrity.json",
            {
                p.relative_to(root).as_posix(): sha256_file(p)
                for p in sorted(root.rglob("*"))
                if p.is_file()
            },
        )
    write_json_atomic(private / "answer-key.json", answer_key)
    write_json_atomic(
        private / "receipt.json",
        {
            "schema": "creative-detail-reader-build-v1",
            "evaluation_id": evaluation_id,
            "execution_sha256": sha256_file(campaign / "execution.json"),
            "corpus_sha256": plan["corpus_sha256"],
            "readers": 2,
            "pairs_per_reader": 32,
            "images_local_only": True,
            "archive_created": False,
            "human_votes": 0,
            "lab_reuse": ["RunRecord", "_validate_case_alignment", "_copy_artifact"],
        },
    )
    print(f"Two local readers created: {destination}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign", type=Path, required=True)
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--presentation-seed", type=int, default=2026092506)
    args = parser.parse_args()
    build_readers(
        args.campaign.resolve(),
        args.corpus.resolve(),
        args.output.resolve(),
        args.presentation_seed,
    )


if __name__ == "__main__":
    main()
