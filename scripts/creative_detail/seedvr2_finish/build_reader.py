"""Four masked F/A pairs only; VAE controls remain in the operator records."""

from __future__ import annotations

import argparse
import json
import random
import uuid
from pathlib import Path
from typing import Any

from jinja2 import Environment
from markupsafe import Markup
from PIL import Image

from raster_upscale.evaluation.builder import _copy_artifact
from raster_upscale.runs.schema import RunRecord
from raster_upscale.storage import write_json_atomic
from scripts.creative_detail.build_reader import load_runs
from scripts.creative_detail.plan_campaign import PILOTS, sha256_file
from scripts.creative_detail.run_pilots import checked_path
from scripts.creative_detail.seedvr2_finish.run import MODEL, pilot_plan


def validated_runs(
    campaign: Path, previous: Path, corpus: Path
) -> dict[tuple[str, str], tuple[Path, RunRecord]]:
    plan = json.loads((campaign / "plan.json").read_text())
    if plan != pilot_plan(previous, corpus):
        raise ValueError("finish plan differs from frozen protocol or parent runs")
    execution = json.loads((campaign / "execution.json").read_text())
    if execution["status"] != "succeeded" or execution["plan_sha256"] != sha256_file(
        campaign / "plan.json"
    ):
        raise ValueError("finish campaign incomplete or changed")
    rows = {r["run_id"]: r for r in plan["runs"]}
    if len(execution["runs"]) != 8 or {r["run_id"] for r in execution["runs"]} != set(rows):
        raise ValueError("exactly eight finish runs required")
    loaded = {}
    for item in execution["runs"]:
        row = rows[item["run_id"]]
        directory = Path(item["run_directory"]).resolve(strict=True)
        if not directory.is_relative_to(campaign.resolve()) or item["status"] != "succeeded":
            raise ValueError("failed run or path outside campaign")
        if sha256_file(directory / "run.json") != item["run_sha256"]:
            raise ValueError("finish record changed")
        record = RunRecord.model_validate_json((directory / "run.json").read_text())
        if (
            str(record.status) != "succeeded"
            or record.request.model_id != MODEL
            or record.request.parameters != row["parameters"]
            or record.request.seed != row["seed"]
            or record.context.get("parent_run_sha256") != row["parent_sha256"]
            or record.context.get("case_id") != row["case_id"]
            or record.reference is not None
            or record.input is None
            or record.output is None
            or record.input["normalized"]["sha256"] != row["input_sha256"]
        ):
            raise ValueError("finish record differs from declared row")
        for name, meta in (
            ("input_normalized", record.input["normalized"]),
            ("output", record.output),
        ):
            path = checked_path(directory, record.artifacts[name], meta["sha256"])
            with Image.open(path) as image:
                if image.mode != "RGB" or image.size != (row["width"], row["height"]):
                    raise ValueError("same-size RGB8 contract changed")
        if not record.provenance.assets or any(not a.verified for a in record.provenance.assets):
            raise ValueError("unverified finish assets")
        metrics = record.adapter_metrics
        refined = row["arm"] == "F"
        if (
            metrics["effective_steps"] != (3 if refined else 0)
            or metrics["noise_additions"] != (1 if refined else 0)
            or metrics["effective_strength"] != (0.1 if refined else None)
            or metrics["latent_resized"] is not False
            or metrics["phases"]["refine"]["denoiser_loaded"] != refined
        ):
            raise ValueError("wrong refinement/noise/resize contract")
        assets = metrics["worker_ready_metrics"]["runtime_provenance"]["assets"]
        hashes = [a["sha256"] for a in assets if a["id"] == "lab-worker-code"]
        if hashes != [plan["worker_sha256"]]:
            raise ValueError("worker changed during campaign")
        loaded[(row["arm"], row["case_id"])] = (directory, record)
    return loaded


def build(campaign: Path, previous: Path, corpus: Path, destination: Path) -> None:
    refined = validated_runs(campaign, previous, corpus)
    old_plan, originals = load_runs(previous, corpus)
    runs = originals | refined
    rois = {r["case_id"]: r["rois"] for r in old_plan["arms"][0]["runs"]}
    rng = random.Random(2026092508)
    order = []
    for stratum in (PILOTS[:2], PILOTS[2:]):
        flip = rng.choice((False, True))
        for n, case in enumerate(stratum):
            order.append((case, *(("A", "F") if flip ^ bool(n) else ("F", "A"))))
    rng.shuffle(order)
    destination.mkdir(parents=True, exist_ok=False)
    private = destination / "operator-only"
    private.mkdir()
    root = destination / "reader-1"
    root.mkdir()
    study: dict[str, Any] = {
        "schema": "creative-detail-reader-v1",
        "evaluation_id": uuid.uuid4().hex,
        "reader_slot": "reader-1",
        "items": [],
    }
    key = {}
    for case, left, right in order:
        pair = uuid.uuid4().hex[:16]
        folder = root / "assets" / pair
        folder.mkdir(parents=True)
        item: dict[str, Any] = {"pair_id": pair, "case_id": case, "rois": []}
        for label, arm, artifact in (
            ("source", "A", "input_normalized"),
            ("left", left, "output"),
            ("right", right, "output"),
        ):
            directory, record = runs[(arm, case)]
            item[label] = _copy_artifact(directory, record, artifact, folder / f"{label}.png").path
        for roi in rois[case]:
            cropped = {"id": roi["id"]}
            x, y, w, h = (roi[k] for k in ("x", "y", "width", "height"))
            for label in ("source", "left", "right"):
                box = (
                    (x // 2, y // 2, (x + w + 1) // 2, (y + h + 1) // 2)
                    if label == "source"
                    else (x, y, x + w, y + h)
                )
                target = folder / f"{roi['id']}-{label}.png"
                with Image.open(root / item[label]) as image:
                    image.crop(box).save(target)
                cropped[label] = target.relative_to(root).as_posix()
            item["rois"].append(cropped)
        study["items"].append(item)
        key[pair] = {"case_id": case, "left": left, "right": right}
    template = Environment(autoescape=True).from_string(
        Path(__file__).parent.parent.joinpath("reader.html.j2").read_text()
    )
    payload = Markup(json.dumps(study, ensure_ascii=False).replace("</", "<\\/"))
    (root / "index.html").write_text(template.render(study_json=payload))
    write_json_atomic(root / "study.json", study)
    write_json_atomic(
        private / "answer-key.json",
        {
            "evaluation_id": study["evaluation_id"],
            "presentation_seed": 2026092508,
            "readers": {"reader-1": key},
        },
    )
    write_json_atomic(
        private / "reader-1-integrity.json",
        {
            p.relative_to(root).as_posix(): sha256_file(p)
            for p in sorted(root.rglob("*"))
            if p.is_file()
        },
    )
    write_json_atomic(
        private / "receipt.json",
        {
            "evaluation_id": study["evaluation_id"],
            "pairs": 4,
            "human_votes": 0,
            "execution_sha256": sha256_file(campaign / "execution.json"),
            "source": "original LR",
            "images_local_only": True,
            "archive_created": False,
            "controls_V": "retained outside reader; no human comparison added",
        },
    )
    print(f"Four masked pairs ready: {root}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign", type=Path, required=True)
    parser.add_argument("--previous", type=Path, required=True)
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    build(
        args.campaign.resolve(),
        args.previous.resolve(),
        args.corpus.resolve(),
        args.output.resolve(),
    )
