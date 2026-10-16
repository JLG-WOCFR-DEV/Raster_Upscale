#!/usr/bin/env python3
"""Plan offline du pilote creative-detail. JSON seulement : pas de pixels, pas de GPU."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import NoReturn

REPO = Path(__file__).resolve().parents[2]
RECEIPT_REL = "docs/cd/evidence/CD-02-corpus-validation.json"
LOCK_REL = "scripts/creative_detail/public-corpus-lock.json"
PILOTS = ("hr-01", "hr-02", "lr-01", "lr-02")
ARMS = ("A", "B", "C020", "C035", "D020", "D035", "E")
RUNTIME = {
    "pytorch": "2.13.0",
    "diffusers": "0.35.1",
    "transformers": "4.57.1",
    "accelerate": "1.10.1",
    "safetensors": "0.6.2",
    "huggingface_hub": "0.36.0",
}
CD_REVISION = {
    "sesqui": "befae004248c403f38b76b9f65fd43b901ea3eaa",
    "sdxl_id": "stabilityai/stable-diffusion-xl-base-1.0",
    "sdxl": "462165984030d82259a11f4367a4eed129e94a7b",
    "source": "CD-03",
    "weights_locally_hashed_in_cd03": False,
}
LOCK_KEYS = ("seed", "crop_xywh", "rois", "split", "stratum", "identity_group")


def die(message: str) -> NoReturn:
    print(f"plan_campaign: {message}", file=sys.stderr)
    raise SystemExit(2)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        die(f"JSON illisible {path}: {exc}")
    if not isinstance(data, dict):
        die(f"{path} doit être un objet JSON")
    return data


def require_cases(doc: dict, label: str) -> list[dict]:
    rows = doc.get("cases")
    if (
        not isinstance(rows, list)
        or len(rows) != 12
        or not all(isinstance(row, dict) for row in rows)
    ):
        die(f"{label} : 12 cas requis")
    ids = [row.get("case_id") for row in rows]
    if not all(isinstance(item, str) for item in ids) or len(set(ids)) != 12:
        die(f"{label} : case_id manquant ou en double")
    return rows


def rel_path(value: object, label: str) -> str:
    if not isinstance(value, str) or not value or "\\" in value:
        die(f"{label} : chemin relatif requis")
    path = Path(value)
    if path.is_absolute() or ".." in path.parts or path.as_posix() != value:
        die(f"{label} sort du corpus : {value}")
    return value


def hex_sha(value: object, label: str) -> str:
    if isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value):
        return value
    die(f"{label} : sha256 hex minuscule requis")


def path_and_sha(case: dict, role: str) -> tuple[object, object]:
    flat = (case.get(f"{role}_path"), case.get(f"{role}_sha256"))
    nested = case.get(role)
    if isinstance(nested, dict):
        found = (nested.get("path"), nested.get("sha256"))
        if any(item is not None for item in flat) and found != flat:
            die(f"{case['case_id']} : {role} contredit")
        return found
    if nested is not None:
        die(f"{case['case_id']} : {role} objet ou null")
    return flat


def geometry_for(case: dict, lock: dict) -> dict:
    out_w, out_h = lock.get("expected_output_width"), lock.get("expected_output_height")
    if not isinstance(out_w, int) or not isinstance(out_h, int) or out_w % 2 or out_h % 2:
        die(f"{lock['case_id']} : sortie du lock invalide")
    expect = {
        "input_width": out_w // 2,
        "input_height": out_h // 2,
        "output_width": out_w,
        "output_height": out_h,
        "scale": 2,
        "crop_xywh": lock["crop_xywh"],
    }
    width, height = expect["input_width"], expect["input_height"]
    in_band = 256 <= width <= 512 and 256 <= height <= 512 and width % 32 == 0 and height % 32 == 0
    if not in_band:
        die(f"{case['case_id']} : entrée hors contrat CD-03")
    supplied = case.get("geometry")
    keys = ("input_width", "input_height", "output_width", "output_height")
    if supplied is not None and (
        not isinstance(supplied, dict)
        or supplied.get("scale", 2) != 2
        or any(supplied.get(key) != expect[key] for key in keys)
    ):
        die(f"{case['case_id']} : geometry diffère du lock ×2")
    return expect


def reference_of(case: dict) -> tuple[str | None, str | None]:
    path, digest = path_and_sha(case, "reference")
    if case["stratum"] == "native_lr":
        if path is not None or digest is not None:
            die(f"{case['case_id']} : native_lr sans vérité terrain")
        return None, None
    if case["stratum"] != "reference":
        die(f"{case['case_id']} : stratum inconnu")
    label = case["case_id"]
    return rel_path(path, f"{label} reference"), hex_sha(digest, f"{label} reference")


def align(corpus_rows: list[dict], lock_rows: list[dict]) -> dict[str, dict]:
    lock_by = {row["case_id"]: row for row in lock_rows}
    got = {row["case_id"]: row for row in corpus_rows}
    if set(got) != set(lock_by):
        die("les case_id du corpus diffèrent du lock")
    pilots = [row["case_id"] for row in lock_rows if row.get("split") == "pilot"]
    reserved = sum(row.get("split") == "validation" for row in lock_rows)
    if pilots != list(PILOTS) or reserved != 8:
        die("pilotes ou réserves du lock inattendus")
    prepared: dict[str, dict] = {}
    for case_id, lock in lock_by.items():
        case = got[case_id]
        if any(case.get(key) != lock.get(key) for key in LOCK_KEYS) or lock["split"] not in (
            "pilot",
            "validation",
        ):
            die(f"{case_id} : seed, crop, ROI, split, strate ou identité diffère du lock")
        input_path, input_sha = path_and_sha(case, "input")
        ref_path, ref_sha = reference_of(case)
        prepared[case_id] = {
            "case_id": case_id,
            "identity_group": lock["identity_group"],
            "stratum": lock["stratum"],
            "split": lock["split"],
            "seed": lock["seed"],
            "input_path": rel_path(input_path, f"{case_id} input"),
            "input_sha256": hex_sha(input_sha, f"{case_id} input"),
            "reference_path": ref_path,
            "reference_sha256": ref_sha,
            "geometry": geometry_for(case, lock),
            "rois": lock["rois"],
        }
    if len({prepared[case_id]["identity_group"] for case_id in PILOTS}) != 4:
        die("les quatre pilotes doivent avoir des identités distinctes")
    return prepared


def arm_spec(arm_id: str) -> dict:
    if arm_id == "A":
        model, revision, device, dtype = (
            "mflux-seedvr2-3b",
            "09ced71023636e9bc8cdf9cdecfb2625d1e691e8",
            "mlx",
            "bf16",
        )
        params = {"quantize_bits": 8, "softness": 0}
        fixed = {"asset_hashes": "record actual runtime assets"}
    elif arm_id == "B":
        model, revision, device, dtype = (
            "sd-latent-x2",
            "416b1f2c11d0abe15a73e2f30c697c408dfdb2a9",
            "mps",
            "fp32",
        )
        params = {"steps": 20}
        fixed = {"guidance_scale": 0, "prompt": ""}
    else:
        model, revision, device, dtype = "sdxl-sesqui-x2", CD_REVISION, "mps", "fp32"
        inactive = arm_id == "E"
        kind = "bicubic" if arm_id.startswith("D") else "sesqui_no_refine" if inactive else "sesqui"
        strength = 0.35 if arm_id.endswith("035") else 0.2
        params = {"arm": kind, "strength": strength, "steps": 30}
        fixed = {
            "guidance_scale": 1.0,
            "prompt": "",
            "negative_prompt": None,
            "scheduler": "EulerDiscreteScheduler",
            "scaling_factor": 0.13025,
            "effective_strength": None if inactive else strength,
            "expected_effective_steps": 0 if inactive else (6 if strength == 0.2 else 10),
        }
    return {
        "model": model,
        "model_revision": revision,
        "device": device,
        "dtype": dtype,
        "params": params,
        "fixed_contract": fixed,
    }


def build(corpus: dict, lock: dict, corpus_sha: str, lock_sha: str) -> tuple[dict, dict]:
    prepared = align(require_cases(corpus, "corpus"), require_cases(lock, "lock"))
    arms = []
    for arm_id in ARMS:
        spec = arm_spec(arm_id)
        runs = []
        for case_id in PILOTS:
            base = prepared[case_id]
            if base["split"] != "pilot":
                die(f"{case_id} n'est pas pilote")
            runs.append(
                {
                    "run_id": f"{arm_id}/{case_id}",
                    "arm_id": arm_id,
                    "executed": False,
                    "output_scale": 2,
                    **base,
                    "model": spec["model"],
                    "model_revision": spec["model_revision"],
                    "device": spec["device"],
                    "dtype": spec["dtype"],
                    "params": spec["params"],
                }
            )
        arms.append({"arm_id": arm_id, **spec, "runs": runs})
    if sum(len(arm["runs"]) for arm in arms) != 28:
        die("le plan ne contient pas 28 runs")
    excluded = [row["case_id"] for row in lock["cases"] if row["split"] == "validation"]
    plan = {
        "schema": "creative-detail-pilot-plan-v1",
        "campaign_id": "creative-detail-pilot-v1",
        "executed": False,
        "gpu_executed": False,
        "measured_claim": False,
        "intensity_selected": None,
        "corpus_sha256": corpus_sha,
        "source_lock_sha256": lock_sha,
        "source_lock": LOCK_REL,
        "receipt": RECEIPT_REL,
        "contract": {
            "protocol": "docs/preregistrations/2026-09-25-creative-detail.md",
            "sdxl_sesqui": "docs/cd/CD-03-sdxl-sesqui-contract.md",
            "runtime_versions": RUNTIME,
            **CD_REVISION,
        },
        "pilot_case_ids": list(PILOTS),
        "validation_case_ids_excluded": excluded,
        "run_count": 28,
        "grouping": "arm-then-case",
        "arms": arms,
    }
    empty = (
        "overall",
        "eyelashes",
        "skin",
        "identity_expression_change_left",
        "identity_expression_change_right",
        "coherence_left",
        "coherence_right",
        "artifacts_left",
        "artifacts_right",
        "comment",
        "reader_id",
        "recorded_at",
        "pair_id",
    )
    choice, change = (
        ["left", "right", "tie", "unjudgeable"],
        ["none", "minor", "major", "unjudgeable"],
    )
    ballot = {
        "schema": "creative-detail-ballot-template-v1",
        "votes_collected": False,
        "masked_evaluation": False,
        "viewer_delivered": False,
        "masking_key_delivered": False,
        "append_only_import_delivered": False,
        "intensity_selected": None,
        "allowed": {
            "overall": choice,
            "eyelashes": choice,
            "skin": choice,
            "identity_expression_change_left": change,
            "identity_expression_change_right": change,
        },
        "pilot_case_ids": list(PILOTS),
        "sheets": [{"case_id": case_id, **dict.fromkeys(empty)} for case_id in PILOTS],
    }
    return plan, ballot


def main() -> None:
    parser = argparse.ArgumentParser(description="Écrit le plan pilote creative-detail.")
    parser.add_argument("--corpus", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    corpus_path, output = Path(args.corpus), Path(args.output)
    if output.exists():
        die(f"sortie déjà présente : {output}")
    receipt_path, lock_path = REPO / RECEIPT_REL, REPO / LOCK_REL
    for path in (corpus_path, receipt_path, lock_path):
        if not path.is_file():
            die(f"fichier absent : {path}")
    receipt = load_json(receipt_path)
    corpus_sha, lock_sha = sha256_file(corpus_path), sha256_file(lock_path)
    if corpus_sha != receipt.get("corpus_sha256"):
        die("sha256 du corpus différent du reçu CD-02")
    if lock_sha != receipt.get("source_lock_sha256"):
        die("sha256 du source-lock différent du reçu CD-02")
    counts = (receipt.get("cases"), receipt.get("pilot"), receipt.get("validation"))
    if counts != (12, 4, 8) or receipt.get("model_outputs") != 0:
        die("reçu CD-02 inattendu")
    corpus = load_json(corpus_path)
    if corpus.get("schema") != "creative-detail-study-v1":
        die("schema corpus attendu : creative-detail-study-v1")
    archived = corpus_path.parent / "source-lock.json"
    if not archived.is_file() or sha256_file(archived) != lock_sha:
        die("source-lock archivé absent ou altéré")
    plan, ballot = build(corpus, load_json(archived), corpus_sha, lock_sha)
    try:
        output.mkdir()
    except OSError as exc:
        die(f"création refusée : {exc}")
    rendered = json.dumps
    for name, payload in (("plan.json", plan), ("ballot-template.json", ballot)):
        (output / name).write_text(
            rendered(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    print(f"écrit {output / 'plan.json'} (28 runs) et ballot-template.json")


if __name__ == "__main__":
    main()
